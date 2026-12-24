# ADR-015: Rehearse the deployment in a virtual machine

**Status:** accepted, November 2026. Extended until December 2026.

## Context

Many problems appear only on a real server: file permissions, service order, proxy
headers, limits shared between processes. Renting a server for a demo costs money,
and it should not hold real data before it is proven.

## Decision

- A script builds a local virtual machine from a clean snapshot, installs the app
  the way a server would, and loads demo data.
- It opens a temporary public address, so the site can be tried on real phones.
  **Anyone with that address can reach the machine**, so it holds invented data only.
- Operator passwords stay in one file outside the repository. The scripts read it as
  plain data and never run it as code.
- Demo accounts get new random passwords each time. The demo loader refuses to run
  under production settings unless it finds a marker that only the rehearsal
  machine has.

## Alternatives

Protecting the temporary address with an email code by default. Changed to optional,
because it blocked unattended runs.

## Consequences

The rehearsal proves the setup, but not a real server's network, certificates, email
or backups. [Deployment](../deployment.md) lists what is still open.
