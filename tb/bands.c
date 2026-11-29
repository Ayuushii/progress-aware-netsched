#include "bands.h"

#include <math.h>
#include <string.h>

#include "common.h"

static const char *names[] = {"fair", "static_qos", "srpt", "edf", "atc"};

int policy_parse(const char *name) {
  for (int i = 0; i < (int)(sizeof names / sizeof *names); i++)
    if (!strcmp(name, names[i])) return i;
  return -1;
}

/* Ranked policies get bands from the controller's octile thresholds over their key. */
int policy_ranked(int policy) { return policy == P_SRPT || policy == P_EDF || policy == P_ATC; }

double rank_key(int policy, const struct opview *v, double p_bar, double k) {
  switch (policy) {
  case P_SRPT:
    return -v->p_i;
  case P_EDF: /* earliest due time first, as in the simulator */
    return -v->due;
  default: { /* ATC: log of A/p_e * exp(-slack / (k p_bar)) */
    double slack = fmax(0.0, v->due - v->t - v->p_i);
    double idx = log(v->A / fmax(v->p_e, 1e-12));
    return p_bar > 0 ? idx - slack / (k * p_bar) : idx;
  }
  }
}

/* Band = number of thresholds above the key: top octile -> 0, bottom -> 7. */
int band_from_key(double key, const double *thr) {
  int b = 0;
  for (int i = 0; i < NBANDS - 1; i++) b += key < thr[i];
  return b;
}

int fixed_band(int policy, int kind) {
  if (policy == P_STATIC_QOS) return kind == K_COLL ? 0 : kind == K_META ? 1 : 2;
  return NBANDS - 1;
}
