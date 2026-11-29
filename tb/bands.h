#pragma once

enum policy { P_FAIR, P_STATIC_QOS, P_SRPT, P_EDF, P_ATC };
enum kind { K_COLL, K_META, K_READ };

/* What a policy may look at for one op. Times and services are in seconds. */
struct opview {
  int kind;
  double A;    /* accelerators of the op's gating event */
  double p_e;  /* remaining work of the event / B */
  double due;  /* op due time d_i */
  double p_i;  /* remaining bytes of the op / B */
  double t;    /* now */
};

int policy_parse(const char *name);
int policy_ranked(int policy);
double rank_key(int policy, const struct opview *v, double p_bar, double k);
int band_from_key(double key, const double *thr);
int fixed_band(int policy, int kind);
