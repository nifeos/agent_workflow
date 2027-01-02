## A later final review

   A final review that continues the earlier reviewer's session follows this section too, and
   answers each Blocking and should-fix item of the earlier review: fixed, answered with a reason
   that holds, or neither. When this section asks it to read the whole change (never in a
   repository that rule 2 of the stopping rules names), or when the pull request became a security
   lane, it posts no review and ends, so the launcher starts a new reviewer.
   After `short`, read the commits since that one. In a repository that rule 2 does not name, read
   the whole change after all when they do more than answer that review's findings, when a merge
   among them resolved a conflict (`git show --remerge-diff --format= <commit>` prints something),
   or when they make the pull request a security lane, and say so. Otherwise do steps 4 to 9 for
   those commits alone, and:
   - under "Earlier review points", name the earlier review and both commits, and say for each of
     its should-fix items whether it is fixed, answered with a reason that holds, or neither;
   - check that the commits break nothing they touch, and that the checks pass at the current head;
   - count a merge of the default branch only for the conflicts it resolved;
   - when the earlier review was cut short ("Time limit", rule 5), also do the steps and read the
     parts that it names as left, as a first review would, even when no commit came after it.

   A new finding elsewhere in the change is Blocking only when it is a security matter, or gives a
   wrong result that has happened in use or plausibly would in normal use, and the finding says
   which. Report any other as a Nit that begins `Outside this round:`, and leave it out of the
   verdict.
