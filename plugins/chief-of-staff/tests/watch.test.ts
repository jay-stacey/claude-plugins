import { expect, test } from 'claude-code/testing'

import {
  WATCH_TOOLS, WRITE_WORD, findServers, gmailQuery, inQuietHours, parseCalendar, parseGmail, parseLinear, parseSlack,
  parseVerdict, ruleTier, slackUserId, verdictTier,
} from '../hooks/watch'
import type { WatchItem } from '../hooks/watch'

// All names, addresses and ids below are made up.

test('every watch tool only reads: no tool name has a write word', async () => {
  for (const tool of Object.values(WATCH_TOOLS)) expect(WRITE_WORD.test(tool)).toBe(false)
  // The check itself catches the write tools these connectors have.
  for (const tool of ['send_message', 'create_draft', 'slack_send_message', 'save_issue', 'trash_thread', 'reply',
    'update_event', 'label_thread', 'slack_schedule_message', 'delete_event', 'forward', 'respond_to_event']) {
    expect(WRITE_WORD.test(tool)).toBe(true)
  }
})

test('findServers finds each connector by its read tool, whatever the server is named', async () => {
  const found = findServers([
    'mcp__0000aaaa-1111__search_threads', 'mcp__0000aaaa-1111__send_message',
    'mcp__2222bbbb-3333__slack_search_public_and_private', 'mcp__4444cccc__list_events',
    'mcp__5555dddd__get_notifications', 'mcp__ccd_pr__get_status', 'Bash',
  ])
  expect(found).toEqual({ gmail: '0000aaaa-1111', slack: '2222bbbb-3333', calendar: '4444cccc', linear: '5555dddd' })
  expect(findServers(['Bash'])).toEqual({})
})

test('slackUserId reads the id from the search tool description', async () => {
  expect(slackUserId("Current logged in user's user_id is U0TEST1234.")).toBe('U0TEST1234')
  expect(slackUserId('no id here')).toBe(null)
})

test('parseGmail keeps the address, a clipped subject and the snippet for the classifier only', async () => {
  const items = parseGmail({ threads: [{ id: 't1', viewUrl: 'https://mail/t1', messages: [{
    id: 'm1', sender: 'Pat Example <pat@example.com>', subject: 'x'.repeat(200), snippet: 'Can you look today?',
    date: '2026-12-02T13:00:00Z' }] }] })
  expect(items.length).toBe(1)
  expect(items[0]).toMatchObject({ id: 'gmail:t1:m1', source: 'gmail', from: 'pat@example.com', url: 'https://mail/t1',
    snippet: 'Can you look today?' })
  expect(items[0]!.title.length).toBe(80)
  expect(parseGmail(null)).toEqual([])
  expect(parseGmail({})).toEqual([])
})

test('parseSlack reads the concise search answer', async () => {
  const text = [
    '# Search Results for: ', '', '## Messages (2 results)', '(2 results)',
    '1. DM with Jay, Sam Test (ID: U0SAM0001): 2026-12-02 08:26:08 EST',
    '> Can you approve the <https://github.com/x/y/pull/1|PR> before lunch?',
    '2. #eng (ID: U0LEE0002): 2026-12-02 08:20:00 EST',
    '> @jay what do you think?',
  ].join('\n')
  const items = parseSlack(text)
  expect(items.map(i => [i.kind, i.from])).toEqual([['dm', 'U0SAM0001'], ['mention', 'U0LEE0002']])
  expect(items[0]!.title).toBe('Can you approve the PR before lunch?')
  expect(parseSlack('no results')).toEqual([])
})

test('parseCalendar marks focus blocks and meetings with other people', async () => {
  const items = parseCalendar({ events: [
    { id: 'e1', summary: '[Focus] Build', description: 'ea:focus\nx', start: { dateTime: '2026-12-02T08:30:00-05:00' } },
    { id: 'e2', summary: 'Sync', start: { dateTime: '2026-12-02T10:00:00-05:00' },
      attendees: [{ email: 'me@example.com', self: true }, { email: 'pat@example.com' }] },
    { id: 'e3', summary: 'Gone', status: 'cancelled', start: { dateTime: '2026-12-02T11:00:00-05:00' } },
  ] }, null)
  expect(items.map(i => [i.id, i.kind, i.hasOthers])).toEqual([['calendar:e1', 'focus', false], ['calendar:e2', 'meeting', true]])
})

test('parseLinear keeps the title, url and priority flag', async () => {
  const items = parseLinear({ notifications: [{ id: 'n1', type: 'issueDue', title: '[OPS] - Something due',
    subtitle: 'Due today', url: 'https://linear.app/x/issue/OPS-1', isPriority: true, updatedAt: '2026-12-02T13:00:00Z' }] })
  expect(items[0]).toMatchObject({ source: 'linear', kind: 'issueDue', isPriority: true, url: 'https://linear.app/x/issue/OPS-1' })
})

const NOW = Date.parse('2026-12-02T15:00:00Z')
const meeting = (mins: number, extra: Partial<WatchItem> = {}): WatchItem => ({
  id: 'calendar:e', source: 'calendar', kind: 'meeting', from: '', title: 'Sync', url: null, at: 0, snippet: '',
  startsAt: NOW + mins * 60_000, hasOthers: true, ...extra,
})

test('ruleTier: a meeting with others is now within 10 minutes, next within 30, then briefing', async () => {
  expect(ruleTier(meeting(8), NOW)?.tier).toBe('now')
  expect(ruleTier(meeting(25), NOW)?.tier).toBe('next')
  expect(ruleTier(meeting(120), NOW)?.tier).toBe('brief')
  expect(ruleTier(meeting(8, { hasOthers: false }), NOW)?.tier).toBe('log')
  expect(ruleTier(meeting(8, { kind: 'focus' }), NOW)?.tier).toBe('log')
  expect(ruleTier(meeting(-20), NOW)?.tier).toBe('log')
})

test('ruleTier logs robot mail and leaves people for the classifier', async () => {
  const mail = (from: string): WatchItem => ({ id: 'g', source: 'gmail', kind: 'email', from, title: 't', url: null, at: NOW, snippet: '' })
  expect(ruleTier(mail('noreply@example.com'), NOW)?.tier).toBe('log')
  expect(ruleTier(mail('notifications@example.com'), NOW)?.tier).toBe('log')
  expect(ruleTier(mail('pat@example.com'), NOW)).toBe(null)
})

test('verdictTier maps urgency to tiers, and Linear priority moves one step up', async () => {
  const item: WatchItem = { id: 'l', source: 'linear', kind: 'issueDue', from: '', title: 't', url: null, at: NOW, snippet: '', isPriority: true }
  expect(verdictTier(item, { ask: 'decide', urgency: 2, summary: '' }).tier).toBe('now')
  expect(verdictTier({ ...item, isPriority: false }, { ask: 'decide', urgency: 2, summary: '' }).tier).toBe('next')
  expect(verdictTier({ ...item, isPriority: false }, { ask: 'read', urgency: 1, summary: '' }).tier).toBe('brief')
  expect(verdictTier({ ...item, isPriority: false }, { ask: 'none', urgency: 0, summary: '' }).tier).toBe('log')
})

test('parseVerdict keeps fixed fields only and strips links and addresses from the summary', async () => {
  expect(parseVerdict('{"ask":"reply","urgency":3,"summary":"Pat asks see https://x.y and pat@example.com"}'))
    .toEqual({ ask: 'reply', urgency: 3, summary: 'Pat asks see and' })
  expect(parseVerdict('```json\n{"ask":"none","urgency":0,"summary":"ok"}\n```')).toEqual({ ask: 'none', urgency: 0, summary: 'ok' })
  expect(parseVerdict('{"ask":"merge","urgency":3,"summary":""}')).toBe(null)
  expect(parseVerdict('{"ask":"reply","urgency":9,"summary":""}')).toBe(null)
  expect(parseVerdict('not json')).toBe(null)
})

test('inQuietHours handles a range across midnight, and none', async () => {
  const at = (h: number, m = 0) => new Date(2026, 11, 2, h, m).getTime()
  expect(inQuietHours('22:00-07:00', at(23))).toBe(true)
  expect(inQuietHours('22:00-07:00', at(6, 59))).toBe(true)
  expect(inQuietHours('22:00-07:00', at(7))).toBe(false)
  expect(inQuietHours('12:00-13:00', at(12, 30))).toBe(true)
  expect(inQuietHours('', at(23))).toBe(false)
  expect(gmailQuery(1_700_000_000_000)).toBe('in:inbox -category:promotions -category:social after:1700000000')
})
