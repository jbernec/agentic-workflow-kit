# What "broken" means in {{PROJECT}}

The AI reviewers read this on every pull request. An **Important** finding
blocks the merge until it is fixed, or dismissed with a reason by
{{APPROVER}}. Anything else is a note.

Important:

1. A secret, key or password in the change.
2. Personal data written to a log.
3. SQL built from strings.
4. One user able to read or change another user's records.
5. A check, test or guard weakened, skipped or deleted without a reason the
   approver accepted.
6. Code outside the task's stated scope.
7. A change that breaks a principle of the constitution.
8. New behaviour that no spec scenario describes.
9. A test changed so that it passes, instead of the code being fixed.

Add a line here when a new kind of breakage is found, and a planted example
the reviewers must catch.
