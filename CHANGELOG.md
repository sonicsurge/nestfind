# Changelog

What changed in each version, newest first. Version numbers follow
[Semantic Versioning](https://semver.org).

## 1.0.1 (December 2026)

- **Fixed:** chat errors appeared as `['File must be 5 MB or smaller.']`, and vanished
  after a few seconds. They are now plain sentences that stay until the next message.
- **Safer:** an unexpected error can no longer show its internal text to a user. Only
  sentences written for users reach them.
- **Fixed:** a null character in a search or a form, and a page number far past the last
  page, caused a server error. They now get a normal answer.
- **Fixed:** when staff added a second feature with the same name, visitors could not
  filter homes by it.
- **Safer:** GitHub now reads the backend's package list, and reports packages with
  known problems.

## 1.0.0 (December 2026)

The first public version. It is built and rehearsed on a virtual machine, and it is not
deployed: [eight checks on a real server](docs/security.md#still-open) come first.

### What it can do

- **Find a home:** search by area, budget, type and distance to a university, on a list
  and an approximate map.
- **Trust the landlord:** staff check an ID and every home before it becomes public. If
  the approval is taken back, the homes go offline.
- **Search with a scout:** follow every stage, chat, and confirm viewings. A fee cannot be
  recorded before a viewing that both sides confirm.
- **Keep a parent informed:** a private link shows the progress and can be revoked.
- **Delete an account:** personal data goes, and evidence about a dishonest landlord
  stays, without the name.
- **Run it as staff:** review IDs and homes, assign scouts, handle reports, record fees
  and edit the public texts.

### How it was built

- **August:** requirements, first decisions, sign-in, and landlord verification.
- **September:** homes, public search, the scout workflow, guardian links, staff pages.
- **October:** a new design, chat, sessions that page scripts cannot read, checked
  uploads, and templates for a production server.
- **November:** the rehearsal server, and repeated security reviews by AI tools.
- **December:** the last review rounds, which brought the total to
  [79 findings, 78 of them closed](docs/security/findings.md). Then the one-command Docker
  demo, the API reference, browser tests, and this documentation.

### Known limits

- No two-factor sign-in, and new accounts do not confirm their email address.
- It moves no money. Staff record payments that were made elsewhere.
- Deleting an account works through the API. The website has no button for it yet.
- The security reviews were not an independent penetration test.

The plans for the next versions are in the
[roadmap](https://github.com/sonicsurge/nestfind/labels/roadmap).
