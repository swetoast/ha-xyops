# Changelog

## 1.0.0

First release. Replaces the [Cronicle integration](https://github.com/swetoast/ha-cronicle), since Cronicle reaches end of life on 31 December 2026 and [xyOps](https://github.com/pixlcore/xyops) is its successor.

- Set up from the UI, with reauthentication, reconfiguration and options for the update interval and the length of the recent jobs list.
- Sensors for active jobs, recent jobs, the last job and failing events, a status sensor per event with its last and next run, and binary sensors for the scheduler and the last job's result.
- A connection sensor per server running xySat.
- Workflows are understood: each step that ran on a server is listed as a job with that server's hostname and the workflow's title, and the event's result is the workflow's overall result.
- Run now buttons, event switches and a scheduler switch (disabled by default).
- Actions `xyops.run_event` (by title or ID, returns the job ID) and `xyops.abort_job`.
- Automation triggers: Job finished, Job succeeded and Job failed, optionally for chosen events only.
- Next run worked out from schedule, interval and single-shot triggers, honouring blackout and range.
- Diagnostics with the API key, addresses, scripts and job texts redacted.
- Entity names, icons, errors, actions and triggers from strings.json and icons.json.
