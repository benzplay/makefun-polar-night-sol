# Polar Night SOL Hourly Sprint

[![make.fun bounty](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242)
[![rank](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/benzplay/makefun-polar-night-sol/rank.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242)
[![reward](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/benzplay/makefun-polar-night-sol/reward.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242)

Entry for the make.fun bounty
[Polar Night SOL Hourly Sprint](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242).

## Strategy

`main.py` (Python 3.13, standard library only, with the kit's
`vendor/makefun_bars.py` shim) is a deterministic long-only bot for
the `agent-fun/bars-replay/v1` harness. It reads the market as a
volatility regime first and a ranking second. Each symbol gets a
risk-adjusted score: its 18-hour drift divided by its own recent
hourly volatility, penalised by how far it sits below its 48-hour
high. A symbol only qualifies when that score is positive, price
holds above a slow 40-hour average, and its hourly volatility is
not in the wildest tail of the universe. Exposure then follows
the regime: when median volatility is calm the bot runs up to
four names at inverse-volatility weights capped at 25%; when
volatility is elevated it runs fewer names at smaller weight;
when the whole universe is falling and volatility is spiking it
holds mostly cash, because beating buy-and-hold in a falling
market is mostly about not owning the fall. Rotation happens
every ten bars. Between rotations a drawdown guard trims a
position by half after a 3% slide from its peak close since
entry and exits it fully after 5%, so a single bad name cannot
eat the book. Sells are sent first; the buys they fund follow on
the next bar, since a sell's proceeds never fund a buy in the
same reply. No clock, environment, network, or unseeded
randomness is read, so the two grading runs agree byte for byte.

## License

MIT. See [LICENSE](LICENSE).
