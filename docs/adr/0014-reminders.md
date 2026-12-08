# 14. Reminders: stored on the server, delivered in the app and on WhatsApp, set by the assistant with a confirmation

Date: 2026-12-09. Status: accepted.

## Context

Users asked to be reminded of their own money tasks: pay a bill, move money to savings, chase a
refund. Bills and subscriptions (milestone 4) already predicts recurring payments from the ledger, but
it cannot hold a note the user writes, a one-off date, or a task that is not a payment.

A reminder only helps if it reaches the user at the right time. FinAI has three places it can do that:
the web app (only while it is open), the browser's Windows notifications (only while a FinAI tab is
open and the user has allowed them), and WhatsApp (any time, but Meta allows free messages only within
24 hours of the user's last message; outside that window only an approved template can be sent).

## Decision

- Reminders are rows in Postgres (`reminders`, migration 0008), owned by one user. Each has text, a due
  time stored in UTC, an optional amount, and a repeat: none, daily, weekly or monthly. Times are read
  and shown in Pakistan time (`FINAI_TIMEZONE`, default Asia/Karachi). A monthly reminder keeps its
  day of the month, so one set for the 31st falls on the 28th/29th/30th in short months and returns
  to the 31st.
- A reminder is **due** from its time (or its snooze time) until it is **done**. Done on a one-off
  finishes it; done on a repeating one moves it to its next time after now. Snooze offers an hour or
  tomorrow at 9 am. Editing a reminder starts it afresh.
- In the app the reminders list refreshes every 30 seconds; a newly due reminder shows once as a pop-up
  with Done and Snooze, as a banner on the Overview, as a count in the sidebar, and as a Windows
  notification when the tab is in the background and permission is given.
- The API runs a one-minute loop that sends each due reminder once to the owner's linked WhatsApp
  number, with Done and Snooze 1 hour buttons (`rem:<id>:d|s`, handled like the other buttons). It is
  sent again only after a snooze or when it moves to its next time (`notified_for` records the time it
  was sent for). Outside the 24-hour window it uses the alert template if one is configured and
  otherwise waits in the app. Reminders more than a day late are not sent, so a server that was off
  does not send a burst of old reminders.
- The assistant can list reminders and set one (`set_reminder`) on the web, by voice and on WhatsApp.
  Setting one is a write, so like other writes it is shown to the user and saved only after they
  confirm. The prompt gives the current Pakistan time so "in two hours" and "tomorrow" resolve
  correctly; a date without a time means 9:00 am.

## Consequences

- Reminders work with no new service, but only while the FinAI server is running; on a laptop that is
  asleep they arrive when it wakes (in the app) or not at all on WhatsApp if more than a day late. A
  hosted server or a phone app with local notifications would remove this limit.
- WhatsApp delivery outside the 24-hour window needs an approved template; without one the user must
  message FinAI at least once a day or rely on the app.
- Reminder text the user types goes to Gemini only when they set or ask about reminders through the
  assistant, as with any other assistant question.
