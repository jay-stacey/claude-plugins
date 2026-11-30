# Email rules

## Always keep
- keep | auto | Production incidents | from:alerts@cloudhost.example subject:(Sev0 OR Sev1) -subject:resolved
- keep | auto | Money owed or failed | subject:("payment failed" OR "past due")
- keep | auto | From the CEO | from:casey@acmedms.example

## Archive without asking
- archive | auto | Resolved alerts | from:alerts@cloudhost.example subject:resolved
- archive | auto | Routine receipts | subject:receipt -subject:"payment failed" | Finance/Receipts

## Trash without asking
- trash | auto | Promotions | category:promotions
- trash | auto | GitHub notifications | from:notifications@github.com
- trash | auto | Calendar replies | from:calendar-notification@google.com
