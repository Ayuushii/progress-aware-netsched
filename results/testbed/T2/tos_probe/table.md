| packets | count | TOS = socket TOS at send time | TOS = socket TOS at write time |
|---|---|---|---|
| first send, written after last switch | 1350 | 1350 | 1350 |
| first send, written before last switch | 2221 | 2221 | 0 |
| retransmission, original had other TOS | 571 | 571 | 510 |
