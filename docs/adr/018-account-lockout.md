# ADR-018: Slow down attackers without locking out the owner

**Status:** accepted, December 2026. Extends [ADR-006](006-sessions-and-sign-in.md).

## Context

Limiting failed sign-ins per account creates a new problem: anyone who knows an
email can keep that account locked by typing wrong passwords. The first fix let the
owner in after a password reset, but it also raised the number of guesses an attacker
could make from 4 to 113 a day. Both problems were measured with tests that simulate
days of attack.

## Decision

**Against the attacker**

- After 5 wrong passwords, the account waits 30 seconds. The wait grows in steps to
  15 minutes, and then doubles up to 24 hours.
- The long waits are remembered for 7 days, so an attacker cannot start over
  tomorrow.
- After 100 checked guesses in 30 days, signing in needs a password reset.

**For the owner**

- A password reset clears every limit.
- The reset also gives the owner **one sign-in that skips the wait**, in the same
  browser or through a link in an email. The correct password is still needed, and
  the pass is used up only when a password is really checked.

**For staff**

- A page shows accounts that are under attack, as anonymous codes without emails.

**Measured result:** at most 26 guesses in a day, 32 in a week, and 55 in a month.
Before, a patient attacker had 138 in a week.

## Alternatives

- *Accept the risk* and rely on password rules. Rejected: it exceeds the limit of 100
  consecutive failures in the NIST guidelines (SP 800-63B).
- *Count per account and network together.* Rejected for now: an attacker with many
  networks gets a separate budget on each.
- *A fixed daily limit.* Rejected: it locks the owner out until they reset, every day.

## Consequences

- An owner who does not reset their password may wait up to 24 hours during an attack.
- Two-factor sign-in would be the stronger long-term answer. It is not built yet.

Code: [`throttles.py`](../../backend/apps/accounts/throttles.py),
[`login_grants.py`](../../backend/apps/accounts/login_grants.py). Test:
[`test_login_guess_budget.py`](../../backend/apps/accounts/tests/test_login_guess_budget.py)
