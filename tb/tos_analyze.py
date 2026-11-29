"""Usage: python3 tb/tos_analyze.py <probe_log.txt> <capture.txt> (tcpdump -nn -tt -v -S text).
Classifies each captured data packet of a tos_probe run: does its TOS match the socket TOS when it was sent, or when its bytes were written?"""
import bisect
import re
import sys

log_path, cap_path = sys.argv[1], sys.argv[2]
tog = []  # (time, tos, written stream offset)
for line in open(log_path):
    t, tos, w, _ = line.split()
    tog.append((float(t), int(tos.split('=')[1]), int(w.split('=')[1])))
tog = tog[:-1]  # last line is the final ack, not a switch
times = [x[0] for x in tog]
offs = [x[2] for x in tog]

hdr = re.compile(r'^(\d+\.\d+) IP \(tos (0x[0-9a-f]+)')
body = re.compile(r'Flags \[([^\]]*)\].*?seq (\d+)(?::(\d+))?')
lines = open(cap_path).read().splitlines()
isn, max_end, first_tos = None, 0, ([], [])
stats = {}
for h, b in zip(lines[0::2], lines[1::2]):
    m, n = hdr.match(h), body.search(b)
    if not m or not n:
        continue
    ts, tos = float(m.group(1)), int(m.group(2), 16)
    if 'S' in n.group(1):
        isn = int(n.group(2))
        continue
    if not n.group(3):
        continue
    start, end = int(n.group(2)) - isn - 1, int(n.group(3)) - isn - 1
    i = bisect.bisect_right(times, ts) - 1
    if i < 0 or min(abs(ts - times[i]), abs(times[i + 1] - ts) if i + 1 < len(times) else 1) < 50e-6:
        continue  # too close to a switch to attribute
    tos_tx = tog[i][1]
    tos_wr = tog[bisect.bisect_right(offs, start) - 1][1]
    retx = start < max_end
    max_end = max(max_end, end)
    if retx:
        orig = first_tos[1][bisect.bisect_right(first_tos[0], start) - 1]
        kind = 'retransmission, original had other TOS' if orig != tos_tx else 'retransmission, same TOS as original'
    else:
        first_tos[0].append(start)
        first_tos[1].append(tos)
        kind = 'first send, written before last switch' if tos_tx != tos_wr else 'first send, written after last switch'
    s = stats.setdefault(kind, [0, 0, 0])
    s[0] += 1
    s[1] += tos == tos_tx
    s[2] += tos == tos_wr

print('| packets | count | TOS = socket TOS at send time | TOS = socket TOS at write time |')
print('|---|---|---|---|')
for k in sorted(stats):
    c, a, w = stats[k]
    print(f'| {k} | {c} | {a} | {w} |')
