# How I built this

I am Micaiah Nzue, a computer science student in Kenya. I built Nestfind between August
and December 2026 to learn how a complete web product comes together, from an idea to
something that could run on a server.

## My part, and the AI's part

**AI tools wrote the code.** I used Cursor, Codex and Claude Code, and most commits name
the tool that helped. I think that is worth saying clearly, because it is how I expect
to work, and because the interesting question is what I did with them.

| I did | AI tools did |
|---|---|
| Chose the problem, the users and the rules | Wrote the code and most of the tests |
| Decided between options, and accepted their costs | Listed options with their advantages and risks |
| Set the scope of each change | Wrote tickets and documentation drafts |
| Tested the app and reviewed the work | Searched the code for security problems |
| Merged every pull request | Never merged anything |

## The process

1. **Requirements first.** The first commit holds requirements, user roles and rules, such
   as "nobody pays before a viewing". The code came after.
2. **Decisions on paper.** Every choice that would be hard to undo became a
   [decision record](adr/README.md) with its reasons and costs.
3. **Small tickets.** Each change had one ticket, one branch and one pull request, with
   checks that had to pass.
4. **Review again and again.** From November, AI tools attacked the app in repeated
   security reviews. I decided what to fix and which trade-off to accept.
5. **Rehearse.** The app was installed on a virtual machine built like a real server.

In the last weeks an AI agent also worked through the open security tickets on its own.
It opened pull requests for each one, and none of them reached the main branch until I
merged them.

## What I learned

**A fix can create the next problem.** Limiting wrong passwords per account stopped
guessing, but it let anyone lock an owner out. Fixing that raised the number of possible
guesses from 4 to 113 a day. It took several rounds to get both right
([ADR-018](adr/018-account-lockout.md)).

**Rules belong in the code, not in the text.** The first version *said* that nobody pays
before a viewing, but a scout could mark a viewing as done alone. Now the database itself
refuses it ([ADR-016](adr/016-viewings-and-fees.md)).

**A passing test suite is not a working app.** A new script protection passed its tests
and left pages blank in a real browser. Now a test checks the finished build, and browser
tests use the app like a visitor would.

**AI needs a firm frame.** Without a clear scope, the tools built more than I asked for.
Written tickets, tests that must pass, and one person who merges made the difference.

## What I would do differently

- Write browser tests from the first week, not at the end.
- Keep the planning documents shorter. I wrote far more than anyone needs to read.
- Put the app on a small real server early, and keep it there.

## The history of this repository

This is a cleaned copy of my private working repository. I removed planning papers,
third-party reference files and personal details. The dates and the credits to AI tools
are unchanged. Merge commits that mention an "archived PR" belong to the private
original.
