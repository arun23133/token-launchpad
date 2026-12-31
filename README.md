# Token Launchpad

**A complete token-launch platform toolkit for Web3 teams — factory, vesting, presale and liquidity lock, with the tokenomics maths tested off-chain before you deploy.**

A complete token-launch toolkit: factory + vesting token + presale +
liquidity-lock contracts in dependency-free Solidity, a tested Python
tokenomics/presale/liquidity planner with CLI, and an interactive static
planner page with chart.

> ⚠️ **Unaudited, testnet/educational use only.** Do not launch a real token
> or take investor funds with this code. Token launches/presales are
> regulated in most jurisdictions — get legal advice first. Demo data is
> illustrative and labelled; no real token, users or raise is claimed.

## Problem

Most token launches fail on mechanics, not marketing: vesting that can be
revoked unfairly, presales with no soft-cap refund path, unlocked liquidity
that can be pulled, and tokenomics nobody modelled before TGE. This kit
implements those mechanics explicitly — fixed supply, cliff+linear vesting,
capped presale with refunds, extend-only liquidity locks — and mirrors the
maths in tested Python so allocations and unlock pressure can be checked
before any contract is deployed.

## Features

**Solidity (`^0.8.20`, no external dependencies)**
- `LaunchpadFactory.sol` — deploy tokens for a capped flat fee (overpayment
  refunded), public registry + pagination, pause, two-step ownership.
- `LaunchToken.sol` — fixed supply (no mint after deploy), ERC-20, cliff +
  linear vesting schedules funded from contract balance, revocable schedules
  that still pay vested tokens, pause, holder burn, optional anti-whale
  max-wallet cap with exempt list (LP/vesting), two-step ownership.
- `Presale.sol` — fixed-price sale: soft/hard cap, per-wallet anti-whale
  cap, optional whitelist (batch), pause, claim after success, refund if
  soft cap missed, proceeds only after successful finalize, reentrancy guard.
- `LiquidityLock.sol` — time-lock LP/ERC-20 tokens, extend-only (never
  shorten), withdraw after unlock, pause, reentrancy guard.

**Python (stdlib only) + frontend**
- `src/tokenomics.py` — allocation validation, TGE/cliff/linear unlocks,
  circulating schedule + per-allocation unlock table, FDV/market-cap/implied
  price, valuation scenarios, emission/burn schedule, staking APY,
  heuristic health check (team %, liquidity %, insider %, TGE pressure),
  sell-pressure analysis.
- `src/vesting.py` — date-based vesting: cliff/linear/TGE, releasable
  amounts, monthly and stepped (tranche) schedules.
- `src/presale.py` — rounds with whitelist, min/max per wallet, soft/hard
  cap, finalize/refund, concentration stats, anti-whale holder check.
- `src/liquidity.py` — initial pool price, liquidity % of supply, AMM
  constant-product quotes with price impact, LP lock schedules, depth health.
- `src/cli.py` — `demo`, `vesting`, `presale`, `liquidity` subcommands.
- `frontend/` — static planner (`index.html` + `app.js`, no build/wallet):
  allocations, unlock table, circulating-supply chart, health warnings.

## Quickstart

```bash
git clone https://github.com/arun23133/token-launchpad.git
cd token-launchpad
python3 -m src.cli demo
python3 -m src.cli presale
python3 -m src.cli liquidity --tokens 150000000 --quote 1500000
python3 examples/example_tokenomics.py
python3 -m unittest discover -s tests -v
open frontend/index.html   # macOS; on Linux/Windows use: python3 -m http.server -d frontend 8000
```

Contracts: compile with Solidity `^0.8.20` (Remix/Foundry/Hardhat), deploy
to a **testnet**. Typical flow: `LaunchpadFactory.launchToken(...)` → fund
vesting in the token → optional `Presale` (fund it with sale tokens before
claims) → add liquidity externally → lock LP tokens in `LiquidityLock`.
Contracts compile cleanly with solc 0.8.26 (optimizer enabled, no warnings);
that is not an audit. `Presale.finalize()` is permissionless once the sale
ends so refunds/claims can never be locked by a vanished owner. If you
enable max-wallet,
exempt LP/vesting/presale contracts or their transfers will revert.

## Architecture

```
creator ─▶ LaunchpadFactory ─deploys─▶ LaunchToken (fixed supply, vesting)
buyers  ─▶ Presale (caps/whitelist) ─claim─▶ tokens     │ burn/pause/max-wallet
LP      ─▶ LiquidityLock (extend-only timelock)
off-chain mirrors: tokenomics.py · vesting.py · presale.py · liquidity.py · frontend
```

## Limitations (honest)

- Contracts are **unaudited** (compile-checked with solc 0.8.26,
  optimizer on) — test on a testnet, and get an audit + legal advice
  before any real launch or presale.
- No wallet-connected deployment UI yet; deployment is via
  Remix/Foundry/Hardhat and liquidity is added externally.
- Tokenomics health checks are heuristics (team/insider/TGE percentages),
  not a guarantee of market behaviour.
- Demo token/data are illustrative; no real token, users or raise claimed.

## Roadmap

- [ ] Foundry tests for factory/vesting/presale edge cases
- [ ] Merkle-whitelist presale variant
- [ ] Wallet-connected testnet deployment UI

## Contributing

Keep Solidity/Python dependency-free, mirror maths changes in Python +
frontend with tests, keep unaudited warnings intact.

## License

MIT — see [LICENSE](LICENSE).
