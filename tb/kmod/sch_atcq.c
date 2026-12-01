// SPDX-License-Identifier: GPL-2.0
/* sch_atcq: per-flow priority qdisc for the CS 740 testbed (router only, kernel 5.15).
 * See docs/QDISC_SPEC.md.
 *
 * One FIFO per flow (IPv4 5-tuple). DSCP = (job << 3) | band. A flow's job and starting band
 * come from its first marked packet (its SYN is usually unmarked); unmarked traffic is job 0,
 * band 7, with a small fixed guarantee (unmarked_kbit, like HTB's default class).
 * Band source (param oob): 0 = in-band, the band of the flow's newest packet of its own job;
 * 1 = out-of-band, only updates written to /proc/atcq_ctl change a started flow's band.
 *
 * Dequeue: (1) a job with packets queued and enough fairness credit (credit accrues at
 * alpha * rate / N_active for jobs 1-7, at unmarked_kbit for job 0, capped at a few packets;
 * jobs 1-7 are reset while idle, job 0 keeps its credit like a token bucket) is served first,
 * round-robin among such jobs; (2) otherwise the best current band, round-robin by job
 * and then by flow within the job. The chosen flow's head packet is always sent, so a flow is
 * never reordered. A band change moves the whole flow, including its queued packets.
 * .peek uses qdisc_peek_dequeued: a packet a parent (TBF) has already peeked keeps its turn,
 * so at most one packet (~12 us at 1 Gbps) cannot be reprioritized by a later update.
 *
 * Attach under TBF: tc qdisc add dev X parent 1:1 handle 10: atcq
 * Updates (one per line): "<saddr> <daddr> <sport> <dport> <band> <gen>" > /proc/atcq_ctl.
 * They take the qdisc root lock and are visible to the next dequeue. A generation not newer
 * than the flow's current one is rejected; an update for an unknown flow is counted and dropped.
 * Stats and flows: /proc/atcq_stats */
#include <linux/inet.h>
#include <linux/ip.h>
#include <linux/jhash.h>
#include <linux/module.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/skbuff.h>
#include <linux/slab.h>
#include <linux/uaccess.h>
#include <net/pkt_sched.h>
#include <net/sch_generic.h>

#define NBANDS 8
#define NJOBS 8 /* job 0 = unmarked */
#define HBITS 10
#define CREDIT_CAP (3 * 1514)
#define LAT_BUCKETS 16

static unsigned int rate_mbit = 1000;
module_param(rate_mbit, uint, 0644);
MODULE_PARM_DESC(rate_mbit, "link rate in Mbit/s, used only for fairness floors (TBF shapes)");
static unsigned int alpha = 20;
module_param(alpha, uint, 0644);
MODULE_PARM_DESC(alpha, "fairness share in percent: each backlogged job gets alpha% * rate / N_active");
static unsigned int oob;
module_param(oob, uint, 0644);
MODULE_PARM_DESC(oob, "0: band = newest packet's DSCP; 1: only /proc/atcq_ctl updates change a flow's band");
static unsigned int limit = 10000;
module_param(limit, uint, 0644);
MODULE_PARM_DESC(limit, "total queue limit in packets");
static unsigned int flow_limit = 256;
module_param(flow_limit, uint, 0644);
MODULE_PARM_DESC(flow_limit, "per-flow queue limit in packets");
static unsigned int unmarked_kbit = 100;
module_param(unmarked_kbit, uint, 0644);
MODULE_PARM_DESC(unmarked_kbit, "guaranteed rate for unmarked traffic (job 0), kbit/s");
static unsigned int idle_ms = 1000;
module_param(idle_ms, uint, 0644);
MODULE_PARM_DESC(idle_ms, "free a flow after this long with an empty queue (bounded flow lifetime)");

struct atcq_key {
	__be32 saddr, daddr;
	__be16 sport, dport;
	u8 proto;
};

struct atcq_flow {
	struct hlist_node hnode;
	struct list_head anode; /* in active[band][job] while it has packets */
	struct sk_buff *head, *tail;
	struct atcq_key key;
	u8 job, band, upd_pending;
	u32 qlen;
	u64 gen, last_ns, upd_ns;
};

struct atcq_stats {
	u64 enq, deq, drops_total, drops_flow, drops_nomem, flows_created, flows_freed;
	u64 changes_inband, changes_oob, job_sets, updates, stale, nomatch, bad_lines;
	u64 floor_pkts, prio_pkts;
	u64 lat_n, lat_sum_ns, lat_max_ns, lat_hist[LAT_BUCKETS]; /* promotion accepted -> next dequeue, log2 us */
};

struct atcq_sched_data {
	struct hlist_head hash[1 << HBITS];
	struct list_head active[NBANDS][NJOBS];
	u32 nactive[NBANDS];
	u32 job_qlen[NJOBS];
	u8 rr_job[NBANDS], rr_floor; /* next job to try, per band / for floors */
	s64 credit[NJOBS];
	u64 credit_ns;
	u32 nflows;
	struct atcq_stats st;
};

static struct Qdisc *atcq_inst; /* the single instance on the router, for /proc */
static DEFINE_SPINLOCK(inst_lock);

static void atcq_parse(struct sk_buff *skb, struct atcq_key *k, u8 *dscp)
{
	memset(k, 0, sizeof(*k));
	*dscp = 0;
	if (skb->protocol == htons(ETH_P_IP) && pskb_network_may_pull(skb, sizeof(struct iphdr))) {
		const struct iphdr *iph = ip_hdr(skb);
		__be16 ports[2], *p;

		k->saddr = iph->saddr;
		k->daddr = iph->daddr;
		k->proto = iph->protocol;
		*dscp = iph->tos >> 2;
		if (iph->protocol == IPPROTO_TCP || iph->protocol == IPPROTO_UDP) {
			p = skb_header_pointer(skb, skb_network_offset(skb) + iph->ihl * 4, sizeof(ports), ports);
			if (p) {
				k->sport = p[0];
				k->dport = p[1];
			}
		}
	}
}

static u32 atcq_hash(const struct atcq_key *k)
{
	return jhash_3words((__force u32)k->saddr, (__force u32)k->daddr,
			    ((__force u32)k->sport << 16) | (__force u32)k->dport, k->proto) & ((1 << HBITS) - 1);
}

static bool key_eq(const struct atcq_key *a, const struct atcq_key *b)
{
	return a->saddr == b->saddr && a->daddr == b->daddr && a->sport == b->sport && a->dport == b->dport &&
	       a->proto == b->proto;
}

/* Find the flow. Flows whose queue has been empty for idle_ms are freed when met on the way,
 * including the flow being looked up, so a reused 5-tuple never inherits stale state: its next
 * packet starts a new flow. Only flows with no packets are ever freed. */
static struct atcq_flow *flow_lookup(struct atcq_sched_data *q, const struct atcq_key *k, u64 now)
{
	struct atcq_flow *f, *found = NULL;
	struct hlist_node *tmp;

	hlist_for_each_entry_safe(f, tmp, &q->hash[atcq_hash(k)], hnode) {
		if (f->qlen || now - f->last_ns <= (u64)idle_ms * NSEC_PER_MSEC) {
			if (key_eq(&f->key, k))
				found = f;
		} else {
			hlist_del(&f->hnode);
			kfree(f);
			q->nflows--;
			q->st.flows_freed++;
		}
	}
	return found;
}

static void set_band(struct atcq_sched_data *q, struct atcq_flow *f, u8 band)
{
	if (f->qlen) {
		list_move_tail(&f->anode, &q->active[band][f->job]);
		q->nactive[f->band]--;
		q->nactive[band]++;
	}
	f->band = band;
}

/* First marked packet of a flow created unmarked: the flow joins that job, in that band. */
static void set_job(struct atcq_sched_data *q, struct atcq_flow *f, u8 job, u8 band)
{
	if (f->qlen) {
		list_move_tail(&f->anode, &q->active[band][job]);
		q->nactive[f->band]--;
		q->nactive[band]++;
		q->job_qlen[f->job] -= f->qlen;
		q->job_qlen[job] += f->qlen;
	}
	f->job = job;
	f->band = band;
	q->st.job_sets++;
}

static int atcq_enqueue(struct sk_buff *skb, struct Qdisc *sch, struct sk_buff **to_free)
{
	struct atcq_sched_data *q = qdisc_priv(sch);
	struct atcq_flow *f;
	struct atcq_key k;
	u64 now = ktime_get_ns();
	u8 dscp, job, band;

	if (unlikely(sch->q.qlen >= limit)) {
		q->st.drops_total++;
		return qdisc_drop(skb, sch, to_free);
	}
	atcq_parse(skb, &k, &dscp);
	job = dscp >> 3;
	band = job ? (dscp & 7) : NBANDS - 1;
	f = flow_lookup(q, &k, now);
	if (!f) {
		f = kzalloc(sizeof(*f), GFP_ATOMIC);
		if (unlikely(!f)) {
			q->st.drops_nomem++;
			return qdisc_drop(skb, sch, to_free);
		}
		f->key = k;
		f->job = job;
		f->band = band;
		INIT_LIST_HEAD(&f->anode);
		hlist_add_head(&f->hnode, &q->hash[atcq_hash(&k)]);
		q->nflows++;
		q->st.flows_created++;
	} else if (job && f->job != job) {
		set_job(q, f, job, band);
	} else if (!oob && job == f->job && band != f->band) {
		set_band(q, f, band);
		q->st.changes_inband++;
	}
	if (unlikely(f->qlen >= flow_limit)) {
		q->st.drops_flow++;
		return qdisc_drop(skb, sch, to_free);
	}
	skb->next = NULL;
	if (f->tail)
		f->tail->next = skb;
	else
		f->head = skb;
	f->tail = skb;
	if (!f->qlen++) {
		list_add_tail(&f->anode, &q->active[f->band][f->job]);
		q->nactive[f->band]++;
	}
	q->job_qlen[f->job]++;
	f->last_ns = now;
	sch->q.qlen++;
	qdisc_qstats_backlog_inc(sch, skb);
	q->st.enq++;
	return NET_XMIT_SUCCESS;
}

static struct atcq_flow *best_flow_of_job(struct atcq_sched_data *q, int j)
{
	int b;

	for (b = 0; b < NBANDS; b++)
		if (!list_empty(&q->active[b][j]))
			return list_first_entry(&q->active[b][j], struct atcq_flow, anode);
	return NULL;
}

static void update_credit(struct atcq_sched_data *q, u64 now)
{
	u64 dt = min_t(u64, now - q->credit_ns, NSEC_PER_SEC), g;
	int j, nact = 0;

	q->credit_ns = now;
	for (j = 1; j < NJOBS; j++)
		nact += q->job_qlen[j] > 0;
	for (j = 0; j < NJOBS; j++) {
		/* bytes per second: job 0 a fixed small guarantee, jobs 1-7 alpha * rate / N_active */
		g = j ? (u64)alpha * rate_mbit * 1000000 / 8 / 100 / max(nact, 1) : (u64)unmarked_kbit * 1000 / 8;
		if (j && !q->job_qlen[j]) /* jobs reset when idle; job 0 keeps its bucket, like HTB's default class */
			q->credit[j] = 0;
		else
			q->credit[j] = min_t(s64, CREDIT_CAP, q->credit[j] + (s64)div64_u64(g * dt, NSEC_PER_SEC));
	}
}

static struct sk_buff *atcq_dequeue(struct Qdisc *sch)
{
	struct atcq_sched_data *q = qdisc_priv(sch);
	struct atcq_flow *f = NULL;
	struct sk_buff *skb;
	u64 now;
	int b, i, j;

	if (!sch->q.qlen)
		return NULL;
	now = ktime_get_ns();
	update_credit(q, now);

	for (i = 0; i < NJOBS && !f; i++) { /* 1: fairness floors */
		j = (q->rr_floor + i) % NJOBS;
		if (q->job_qlen[j]) {
			struct atcq_flow *c = best_flow_of_job(q, j);

			if (c && q->credit[j] >= qdisc_pkt_len(c->head)) {
				f = c;
				q->rr_floor = (j + 1) % NJOBS;
				q->credit[j] -= qdisc_pkt_len(c->head);
				q->st.floor_pkts++;
			}
		}
	}
	for (b = 0; b < NBANDS && !f; b++) { /* 2: best band, round-robin by job */
		if (!q->nactive[b])
			continue;
		for (i = 0; i < NJOBS; i++) {
			j = (q->rr_job[b] + i) % NJOBS;
			if (!list_empty(&q->active[b][j])) {
				f = list_first_entry(&q->active[b][j], struct atcq_flow, anode);
				q->rr_job[b] = (j + 1) % NJOBS;
				q->st.prio_pkts++;
				break;
			}
		}
	}
	if (WARN_ON_ONCE(!f))
		return NULL;

	skb = f->head; /* 3: the flow's head packet */
	f->head = skb->next;
	if (!f->head)
		f->tail = NULL;
	skb_mark_not_on_list(skb);
	q->job_qlen[f->job]--;
	if (!--f->qlen) {
		list_del_init(&f->anode);
		q->nactive[f->band]--;
	} else {
		list_move_tail(&f->anode, &q->active[f->band][f->job]); /* round-robin by flow */
	}
	f->last_ns = now;
	if (f->upd_pending) {
		u64 lat = now - f->upd_ns;

		f->upd_pending = 0;
		q->st.lat_n++;
		q->st.lat_sum_ns += lat;
		q->st.lat_max_ns = max(q->st.lat_max_ns, lat);
		q->st.lat_hist[min_t(int, LAT_BUCKETS - 1, ilog2(div_u64(lat, NSEC_PER_USEC) | 1))]++;
	}
	sch->q.qlen--;
	qdisc_qstats_backlog_dec(sch, skb);
	qdisc_bstats_update(sch, skb);
	q->st.deq++;
	return skb;
}

static void atcq_free_all(struct Qdisc *sch)
{
	struct atcq_sched_data *q = qdisc_priv(sch);
	struct atcq_flow *f;
	struct hlist_node *tmp;
	int h, b, j;

	for (h = 0; h < (1 << HBITS); h++) {
		hlist_for_each_entry_safe(f, tmp, &q->hash[h], hnode) {
			if (f->head)
				rtnl_kfree_skbs(f->head, f->tail);
			hlist_del(&f->hnode);
			kfree(f);
		}
	}
	for (b = 0; b < NBANDS; b++) {
		for (j = 0; j < NJOBS; j++)
			INIT_LIST_HEAD(&q->active[b][j]);
		q->nactive[b] = 0;
	}
	memset(q->job_qlen, 0, sizeof(q->job_qlen));
	memset(q->credit, 0, sizeof(q->credit));
	q->nflows = 0;
	sch->q.qlen = 0;
	sch->qstats.backlog = 0;
}

static void atcq_reset(struct Qdisc *sch)
{
	atcq_free_all(sch);
}

static int atcq_init(struct Qdisc *sch, struct nlattr *opt, struct netlink_ext_ack *extack)
{
	struct atcq_sched_data *q = qdisc_priv(sch);
	int h, b, j;

	memset(q, 0, sizeof(*q));
	for (h = 0; h < (1 << HBITS); h++)
		INIT_HLIST_HEAD(&q->hash[h]);
	for (b = 0; b < NBANDS; b++)
		for (j = 0; j < NJOBS; j++)
			INIT_LIST_HEAD(&q->active[b][j]);
	q->credit_ns = ktime_get_ns();
	spin_lock(&inst_lock);
	atcq_inst = sch;
	spin_unlock(&inst_lock);
	return 0;
}

static void atcq_destroy(struct Qdisc *sch)
{
	spin_lock(&inst_lock);
	if (atcq_inst == sch)
		atcq_inst = NULL;
	spin_unlock(&inst_lock);
	atcq_free_all(sch);
}

static int atcq_dump(struct Qdisc *sch, struct sk_buff *skb)
{
	return skb->len;
}

static struct Qdisc_ops atcq_qdisc_ops __read_mostly = {
	.id = "atcq",
	.priv_size = sizeof(struct atcq_sched_data),
	.enqueue = atcq_enqueue,
	.dequeue = atcq_dequeue,
	.peek = qdisc_peek_dequeued,
	.init = atcq_init,
	.reset = atcq_reset,
	.destroy = atcq_destroy,
	.dump = atcq_dump,
	.owner = THIS_MODULE,
};

/* ---- /proc ---- */

static int atcq_stats_show(struct seq_file *m, void *v)
{
	struct atcq_sched_data *q;
	struct atcq_flow *f;
	struct Qdisc *sch;
	spinlock_t *root_lock;
	int h, i, shown = 0;

	spin_lock(&inst_lock);
	sch = atcq_inst;
	if (!sch) {
		spin_unlock(&inst_lock);
		seq_puts(m, "no atcq instance\n");
		return 0;
	}
	q = qdisc_priv(sch);
	root_lock = qdisc_lock(qdisc_root_sleeping(sch));
	spin_lock_bh(root_lock);
	seq_printf(m, "params rate_mbit %u alpha %u oob %u limit %u flow_limit %u idle_ms %u unmarked_kbit %u\n",
		   rate_mbit, alpha, oob, limit, flow_limit, idle_ms, unmarked_kbit);
	seq_printf(m, "qlen %u backlog %u flows %u enq %llu deq %llu\n", sch->q.qlen, sch->qstats.backlog, q->nflows,
		   q->st.enq, q->st.deq);
	seq_printf(m, "drops total %llu flow %llu nomem %llu\n", q->st.drops_total, q->st.drops_flow,
		   q->st.drops_nomem);
	seq_printf(m, "flows created %llu freed %llu\n", q->st.flows_created, q->st.flows_freed);
	seq_printf(m, "band_changes inband %llu oob %llu job_sets %llu\n", q->st.changes_inband, q->st.changes_oob,
		   q->st.job_sets);
	seq_printf(m, "updates %llu stale %llu nomatch %llu bad_lines %llu\n", q->st.updates, q->st.stale,
		   q->st.nomatch, q->st.bad_lines);
	seq_printf(m, "dequeue floor %llu prio %llu\n", q->st.floor_pkts, q->st.prio_pkts);
	seq_printf(m, "promotion_to_dequeue n %llu mean_ns %llu max_ns %llu hist_log2us", q->st.lat_n,
		   q->st.lat_n ? div64_u64(q->st.lat_sum_ns, q->st.lat_n) : 0, q->st.lat_max_ns);
	for (i = 0; i < LAT_BUCKETS; i++)
		seq_printf(m, " %llu", q->st.lat_hist[i]);
	seq_puts(m, "\nflow saddr daddr sport dport job band qlen gen\n");
	for (h = 0; h < (1 << HBITS) && shown < 256; h++)
		hlist_for_each_entry(f, &q->hash[h], hnode) {
			seq_printf(m, "flow %pI4 %pI4 %u %u %u %u %u %llu\n", &f->key.saddr, &f->key.daddr,
				   ntohs(f->key.sport), ntohs(f->key.dport), f->job, f->band, f->qlen, f->gen);
			shown++;
		}
	spin_unlock_bh(root_lock);
	spin_unlock(&inst_lock);
	return 0;
}

static int apply_update(struct atcq_sched_data *q, char *line, u64 now)
{
	char sa[16], da[16];
	unsigned int sport, dport, band;
	unsigned long long gen;
	struct atcq_key k = {.proto = IPPROTO_TCP};
	struct atcq_flow *f;

	if (sscanf(line, "%15s %15s %u %u %u %llu", sa, da, &sport, &dport, &band, &gen) != 6 || band >= NBANDS ||
	    !in4_pton(sa, -1, (u8 *)&k.saddr, -1, NULL) || !in4_pton(da, -1, (u8 *)&k.daddr, -1, NULL))
		return -EINVAL;
	k.sport = htons(sport);
	k.dport = htons(dport);
	q->st.updates++;
	f = flow_lookup(q, &k, now);
	if (!f) {
		q->st.nomatch++;
		return 0;
	}
	if (gen <= f->gen) {
		q->st.stale++;
		return 0;
	}
	f->gen = gen;
	if (band != f->band) {
		bool promote = band < f->band;

		set_band(q, f, band);
		q->st.changes_oob++;
		if (promote && f->qlen) { /* latency is measured for promotions of flows with queued packets */
			f->upd_pending = 1;
			f->upd_ns = now;
		}
	}
	return 0;
}

static ssize_t atcq_ctl_write(struct file *file, const char __user *ubuf, size_t len, loff_t *off)
{
	struct atcq_sched_data *q;
	struct Qdisc *sch;
	spinlock_t *root_lock;
	char *buf, *line, *cur;
	u64 now;

	if (len > 16384)
		return -E2BIG;
	buf = memdup_user_nul(ubuf, len);
	if (IS_ERR(buf))
		return PTR_ERR(buf);
	spin_lock(&inst_lock);
	sch = atcq_inst;
	if (!sch) {
		spin_unlock(&inst_lock);
		kfree(buf);
		return -ENODEV;
	}
	q = qdisc_priv(sch);
	root_lock = qdisc_lock(qdisc_root_sleeping(sch));
	spin_lock_bh(root_lock);
	now = ktime_get_ns();
	cur = buf;
	while ((line = strsep(&cur, "\n")))
		if (*line && apply_update(q, line, now))
			q->st.bad_lines++;
	spin_unlock_bh(root_lock);
	spin_unlock(&inst_lock);
	kfree(buf);
	return len;
}

static const struct proc_ops atcq_ctl_ops = {
	.proc_write = atcq_ctl_write,
};

static int __init atcq_module_init(void)
{
	int err;

	if (!proc_create_single("atcq_stats", 0444, NULL, atcq_stats_show))
		return -ENOMEM;
	if (!proc_create("atcq_ctl", 0200, NULL, &atcq_ctl_ops)) {
		remove_proc_entry("atcq_stats", NULL);
		return -ENOMEM;
	}
	err = register_qdisc(&atcq_qdisc_ops);
	if (err) {
		remove_proc_entry("atcq_ctl", NULL);
		remove_proc_entry("atcq_stats", NULL);
	}
	return err;
}

static void __exit atcq_module_exit(void)
{
	unregister_qdisc(&atcq_qdisc_ops);
	remove_proc_entry("atcq_ctl", NULL);
	remove_proc_entry("atcq_stats", NULL);
}

module_init(atcq_module_init);
module_exit(atcq_module_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Per-flow priority qdisc with fairness floors (CS 740 testbed)");
