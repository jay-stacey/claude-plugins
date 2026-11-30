# Questionnaire phases 2-6 - initializer

Question wording, options, and branching for the setup interview. The focus
profile questions (Phase 7) are in `SKILL.md`. On a re-run, offer the current
answer as the first option.

## Phase 2: Basic Information

### Question 2.1: Name
```
What's your name?
```

### Question 2.2: Nickname
```
What would you like me to call you? (Or same as above)
```

### Question 2.3: Role
```
What's your job title or role?

Examples:
- Software Developer
- Engineering Manager
- Product Manager
- Designer
- Freelancer
```

### Question 2.4: Industry
```
What industry do you work in?

Options:
1. Technology / Software
2. Finance / Banking
3. Healthcare
4. Education
5. Consulting
6. Other (specify)
```

---

## Phase 3: Work Style

### Question 3.1: Working Hours
```
What are your typical working hours?

Options:
1. 8 AM - 5 PM (standard)
2. 9 AM - 6 PM
3. 7 AM - 4 PM (early bird)
4. 10 AM - 7 PM (night owl)
5. Custom (specify)
```

### Question 3.2: Timezone
```
What's your timezone?

Options:
1. Eastern (America/New_York)
2. Central (America/Chicago)
3. Mountain (America/Denver)
4. Pacific (America/Los_Angeles)
5. UTC
6. Other (specify)
```

### Question 3.3: Communication Style
```
How do you prefer to communicate?

Options:
1. Professional - Clear, efficient, results-oriented
2. Friendly - Warm, supportive, encouraging
3. Casual - Relaxed, conversational
4. Formal - Business-appropriate, structured
```

### Question 3.4: Accessibility Preferences
```
Any accessibility preferences? (Select all that apply)

Options:
1. ADHD-friendly - Summaries first, visual hierarchy, celebrate wins
2. Dyslexia-friendly - Simple formatting, clear fonts
3. Low-distraction - Minimal notifications, focused workflow
4. None / Standard
```

---

## Phase 4: Productivity Tools

### Question 4.1: Email Provider
```
Which email provider do you use?

Options:
1. Gmail (Recommended - full integration via the claude.ai Gmail connector)
2. Outlook / Microsoft 365 (Coming soon)
3. Other / None
```

### Question 4.2: Calendar
```
Which calendar do you use?

Options:
1. Google Calendar (Recommended - full integration via the claude.ai Google Calendar connector)
2. Outlook Calendar (Coming soon)
3. Other / None
```

### Question 4.3: Messaging Tool
```
Which messaging tool do you use at work?

Options:
1. Slack (Full integration)
2. Microsoft Teams (Coming soon)
3. Discord
4. Other / None
```

### Question 4.4: Project Management
```
Which project management tool do you use?

Options:
1. Jira (Full integration)
2. Linear (Full integration)
3. Asana (Coming soon)
4. Trello
5. Other / None
```

### Question 4.5: Notes
```
Do you keep markdown notes in a folder?

Options:
1. Yes - I keep markdown notes in a folder
2. No - skip notes integration
```

### Question 4.6: Notes folder (only if 4.5 is Yes)
```
Where is your notes folder, and which subfolder holds daily notes?

Examples:
- C:/Users/you/Notes, daily notes in "daily"
- ~/Obsidian/Vault, daily notes in "journal"
```
Maps to `notes_vault_path` and `notes_daily_folder` (default `daily`). Repeat the
path back to confirm it, because every notes skill stops when the path is
wrong.

---

## Phase 5: Preferences

### Question 5.1: Summary Style
```
How do you like to receive summaries?

Options:
1. Bullet points - Quick, scannable
2. Paragraphs - Detailed context
3. Tables - Organized data
4. Mixed - Bullets for tasks, paragraphs for context
```

### Question 5.2: Emoji Usage
```
Emoji preference?

Options:
1. Heavy - Lots of emojis for visual scanning
2. Light - Some emojis for priority indicators
3. None - Text only
```

### Question 5.3: Morning Routine
```
How detailed should your morning prep be?

Options:
1. Quick overview - Just urgent items (2-3 min)
2. Standard - Full workflow with confirmations (4-6 min)
3. Detailed analysis - Deep dive into everything (8-10 min)
```

### Question 5.4: Celebration Style
```
Should I celebrate your wins?

Options:
1. Yes! - Positive reinforcement helps
2. Sometimes - For big achievements
3. No - Just the facts
```

### Question 5.5: Assistant name and personality
```
What should I call myself, and which tone preset do you want?

Options:
1. Keep "Assistant", neutral professional tone
2. Pick a name, neutral tone
3. Pick a name, warm preset
```
Maps to `assistant_name` and `personality_preset` (presets live in
`config/presets/`; leave empty for neutral).

---

## Phase 6: Personalization (Optional)

### Question 6.1: VIP Contacts
```
Any VIP contacts I should always prioritize? (emails or names, comma-separated)

Examples: boss@company.com, john.smith@client.com

(Leave blank to skip)
```

### Question 6.2: Recurring Commitments
```
Any recurring commitments I should know about?

Examples:
- Team standup every morning at 9 AM
- 1:1 with manager every Tuesday
- Client call every Friday

(Leave blank to skip)
```

### Question 6.3: Industry Terminology
```
Any specific jargon or terminology I should use?

Examples:
- Use "sprint" instead of "iteration"
- Call tickets "issues" not "bugs"

(Leave blank to skip)
```

---
