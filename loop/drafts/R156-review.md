# Draft for the R156 review (not part of the benchmark yet)

`R156-bench.patch` holds two bench additions written on 2026-12-22 for the R156 review and not merged, because the
session ran past its 2 hours (the PC slept). Apply from the repo root with `git apply loop/drafts/R156-bench.patch`,
rerun the self-tests, add the `bench/CHANGELOG.md` and `bench/README.md` rows, then delete this folder.

1. **`bench/protocols/cec.py`, model 6 candidate: HDMI CEC, the design as an initiator that shares the bus.**
   Untested primitive: a sender that checks its own output and withdraws inside the bit when another sender wins
   (arbitration; the CAN models do not have it). One open-drain line, so not C35; no division, no XOR.
   `CecBus` (follower and judge), `CecInitiator` (reference and rival). 4 self-tests; the whole bench suite passed 91/91.
   Mutations: bits LSB first (fails 4 of 4), destination from the wrong nibble (4), free time always 5 bits (2), a
   refusal ignored (2), the loser not withdrawing (1).
   Sources (read 2026-12-22 through a fetch agent):
   - Linux `drivers/media/cec/core/cec-pin.c`
     (https://github.com/torvalds/linux/blob/master/drivers/media/cec/core/cec-pin.c, lines 1-1000 of 1405): start
     bit low 3.5 / 3.7 / 3.9 ms, total 4.3 / 4.5 / 4.7; 0 low 1.3 / 1.5 / 1.7; 1 low 0.4 / 0.6 / 0.8; bit total
     2.05 / 2.4 / 2.75; EOM and ACK positions; arbitration compared only for 1s in the initiator address.
   - https://en.wikipedia.org/wiki/Consumer_Electronics_Control: sample at 1.05 +-0.2 ms; a follower pulls within
     0.35 ms; free time 5 bit periods, 7 after an own success, 3 before a retry; broadcast ACK inverted.
   - https://docs.kernel.org/userspace-api/media/cec/cec-pin-error-inj.html: 16 bytes at most; most leading zeroes win.
   - The HDMI specification itself was not read (the copy found refuses automated fetches).
   Model choices, not sourced: free time is counted from the line's last rising edge (the looser reading); a lost
   arbitration waits 5 bit periods; a frame may stop at a refused block.
2. **`SmartCard(answer_etu=)`**: a card that answers late (12 to 9600 etu, default 16: unchanged behaviour), with
   `test_iso7816_late_card`; ISO self-tests 6/6; ignoring the option fails the new test. The D1 test that uses it is a
   later work step.

Still to do in the review: close model 5; decide C39-C41; FUNDAMENTALS item 11 still says the ISO reader is "not yet
run on the model or the RTL" (it passed in R152).
