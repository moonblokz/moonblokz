Story 6.17 AC0: BLS aggregation without the repeated subgroup check
(moonblokz-crypto-lib abfa7f8). QEMU instruction counts and painted stacks of
the final crypto_timing harness (../6-16-crypto-eval/final, same rebuild
recipe), the aggregate40 operation only; before = 6-16-crypto-eval/final.

  scheme       before (6.16)            after (AC0)              ratio
  bls-min-sig  1 063 640 960 / 9 768 B  275 710 920 / 7 176 B    3.86x
  bls-min-pk   2 858 314 640 / 22 656 B 1 460 960 360 / 17 952 B 1.96x

Hardware re-run: test_crypto/crypto_timing-<scheme>-ac0.uf2 (built from the
story branch). bls-min-sig aggregate_40: 31.4 s -> 5.85 s (5.37x;
hardware-rp2040-bls-min-sig.log). bls-min-pk aggregate_40: 39.6 s -> 20.0 s
(1.98x; hardware-rp2040-bls-min-pk.log).
