# xyOps for Home Assistant

[![Validate](https://github.com/swetoast/ha-xyops/actions/workflows/main.yml/badge.svg)](https://github.com/swetoast/ha-xyops/actions/workflows/main.yml)
[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Follow and control your [xyOps](https://github.com/pixlcore/xyops) job scheduler from Home Assistant: see what is running, what ran and how it went, when each event runs next, and which servers are connected. Start events from dashboards and automations, and react when a job fails.

xyOps is the successor of [Cronicle](https://github.com/jhuckaby/Cronicle), which reaches end of life on 31 December 2026. This integration replaces the [Cronicle integration](https://github.com/swetoast/ha-cronicle) and keeps its entities and attributes, so dashboards built for it carry over. See [Moving from the Cronicle integration](#moving-from-the-cronicle-integration).

## Highlights

- One status sensor per event: OK, failed, running or never run, with the last and next run.
- Running and recent jobs, with the server each one ran on.
- Workflows handled properly: each step on a server counts as a job, and the event shows the workflow's overall result.
- A connection sensor for every server running the xySat agent.
- Automation triggers for finished, successful and failed jobs.
- Run events by title or ID from automations, scripts and dashboards.
- Set up, reauthenticate and reconfigure from the UI. No YAML.

## How it works

```text
xyOps conductor                      Home Assistant
+---------------------+   REST API   +----------------------------+
| events, jobs,       | <----------- | xyOps integration          |
| servers, scheduler  |   API key    | sensors, buttons, switches |
+---------------------+              | actions and triggers       |
          ^                          +----------------------------+
          | xySat agents
   your servers
```

The integration polls the xyOps conductor over its REST API with an API key. Every poll fetches the scheduler state, the events, the running jobs, the 50 newest finished jobs and the connected servers, in parallel. Server details, category and plugin names, and the last run of events that have not run lately are refreshed every 30 minutes, or right away when a new server connects.

## Requirements

- Home Assistant 2026.12.2 or newer.
- xyOps reachable from Home Assistant (the default port is 5522).
- An xyOps API key. See [API key](#api-key).
- HACS 2.0.0 or newer to install through HACS.

## Installation

### HACS

1. Open HACS in Home Assistant.
2. Open the menu and choose **Custom repositories**.
3. Add `https://github.com/swetoast/ha-xyops` as an **Integration** repository.
4. Search for **xyOps** and install it.
5. Restart Home Assistant.

### Manual installation

1. Copy `custom_components/xyops` from this repository into the `custom_components` folder of your Home Assistant configuration, so that the path is `config/custom_components/xyops/manifest.json`.
2. Restart Home Assistant.

## API key

In xyOps, open **API Keys** and add a key for Home Assistant. Reading needs no privileges beyond a valid key. Give the key only what you want Home Assistant to be able to do:

| To use | Privilege |
|---|---|
| Sensors, binary sensors and triggers | none |
| Run now buttons and `xyops.run_event` | Run Jobs |
| `xyops.abort_job` | Abort Jobs |
| Event enabled switches | Edit Events |
| Scheduler enabled switch | Update State |

A key without a privilege still works: the action that needs it answers with an error that names the missing privilege.

Edit Events lets Home Assistant change only the event's enabled flag; scripts and other settings are left as they are. Update State pauses or resumes every schedule in xyOps, so add it only if you want that switch. An administrator key is never needed. (The xyOps API docs list the scheduler call as admin only, but xyOps 1.1.22 accepts Update State.)

## Setup

1. Go to **Settings** > **Devices & services** and select **Add integration**.
2. Search for **xyOps**.
3. Fill in the form:

| Field | Description |
|---|---|
| Host | IP address or host name of the xyOps conductor. |
| Port | Port of the xyOps web interface. The default is 5522. |
| API key | The key from **API Keys** in xyOps. |
| Use HTTPS | Turn on when xyOps is served over HTTPS. |

The integration checks the address and the key before it saves anything. Each xyOps server can be added once.

To change the address or key later, open the integration and choose **Reconfigure**. When xyOps rejects the key, Home Assistant asks for a new one; the entities and their history stay.

## Options

Open the integration and select **Configure**.

| Option | Default | Range | Description |
|---|---:|---:|---|
| Update interval | 30 s | 10–3600 s | How often Home Assistant asks xyOps for news. |
| Jobs listed in Recent jobs | 5 | 1–25 | How many finished jobs the Recent jobs sensor lists in its attributes. |

## Entities

All entities belong to one **xyOps** device. Entity IDs below assume that name.

### Overview

| Entity | State | Attributes |
|---|---|---|
| `sensor.xyops_active_jobs` | Number of running jobs | `jobs`: title, event, server, progress, CPU and memory of each |
| `sensor.xyops_recent_jobs` | Number of jobs listed | `jobs`: the newest finished jobs, with result, duration, server and finish time; `history_total` |
| `sensor.xyops_last_job` | Title of the newest finished job | Its result, duration, server and finish time |
| `sensor.xyops_failing_events` | Number of events whose last run failed | `events`: their titles; `total_events`, `enabled_events` |
| `binary_sensor.xyops_scheduler` | On while the scheduler runs | |
| `binary_sensor.xyops_last_job_failed` | On when the newest finished job failed | Title, exit code, description and server |

### Per event

Created for every event in xyOps, and added or removed when events are. The names follow the event titles.

| Entity | Description | Enabled by default |
|---|---|---|
| `sensor.xyops_<event>` | OK, Failed, Running or Never run. Attributes: `last_run`, `next_run`, `exit_code`, `duration_s`, `description`, `enabled`, `workflow`, `on_demand`, `schedule`, `event_id` | yes |
| `button.xyops_<event>_run_now` | Starts the event now | no |
| `switch.xyops_<event>_enabled` | Enables or disables the event in xyOps | no |

### Per server

| Entity | Description |
|---|---|
| `binary_sensor.xyops_<server>_connected` | On while the server's xySat agent is connected, so it can run jobs. Attributes: hostname, IP address, operating system, xySat version. |

### Scheduler

| Entity | Description | Enabled by default |
|---|---|---|
| `switch.xyops_scheduler_enabled` | Pauses or resumes all scheduled events. Needs the Update State privilege. | no |

Buttons and switches change things in xyOps, so they start disabled. Enable the ones you want under the device.

## Actions

### Run event

Starts a job for an event, like **Run** in xyOps. Give the event's title (not case sensitive) or its ID. The response holds the new job's ID.

```yaml
action: xyops.run_event
data:
  config_entry_id: 01JEXAMPLE0000000000000000
  event: Nightly backup
response_variable: started
```

`started.job_id` is then the ID of the job, and `started.event_id` the event's.

### Abort job

Stops a running job. The IDs of running jobs are in the attributes of `sensor.xyops_active_jobs`.

```yaml
action: xyops.abort_job
data:
  config_entry_id: 01JEXAMPLE0000000000000000
  job_id: jmxiqco4b4jf17p2
```

## Triggers

Three triggers fire once for every finished run of an event. A workflow counts once, with its overall result, not once per step.

| Trigger | Fires when |
|---|---|
| `xyops.job_finished` | a run finishes, whatever the result |
| `xyops.job_succeeded` | a run succeeds |
| `xyops.job_failed` | a run fails |

Both options are optional: `config_entry_id` limits the trigger to one xyOps server, and `entity_id` to the events whose status sensors you pick.

The trigger data holds `event` (title), `event_id`, `job_id`, `success`, `code`, `description`, `elapsed` (seconds), `hostname` (the servers it ran on) and `source`.

In the automation editor, select **Add trigger** and search for **xyOps**.

## Examples

Get a notification when any job fails:

```yaml
triggers:
  - trigger: xyops.job_failed
actions:
  - action: notify.notify
    data:
      title: "{{ trigger.event }} failed"
      message: >
        {{ trigger.description or 'Exit code ' ~ trigger.code }}
        on {{ trigger.hostname or 'xyOps' }}
```

Run a backup event when everyone has left:

```yaml
triggers:
  - trigger: state
    entity_id: zone.home
    to: "0"
actions:
  - action: xyops.run_event
    data:
      config_entry_id: 01JEXAMPLE0000000000000000
      event: Nightly backup
```

Warn when a server's agent has been gone for ten minutes:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.xyops_server_one_connected
    to: "off"
    for: "00:10:00"
actions:
  - action: notify.notify
    data:
      message: server-one can't run xyOps jobs right now.
```

## Moving from the Cronicle integration

xyOps imports a [Cronicle data export](https://github.com/jhuckaby/Cronicle/blob/master/docs/CommandLine.md#data-import-and-export) under **System** > **Import Data...**, with the file format **Cronicle Data Format**. Add all your servers to xyOps first, so events that targeted a server by hostname can be matched. The import replaces existing data and pauses the scheduler. See the [xyOps migration guide](https://github.com/pixlcore/xyops/blob/main/docs/cronicle.md).

After importing, check your events in xyOps. With xyOps 1.1.22, two things needed fixing by hand:

- Events whose targets still show a hostname instead of a server or group: pick the server again.
- Converted multiplex events (now workflows) whose job node has the algorithm `multiplex`: set it to **Random**, or every run aborts with "Unknown algorithm".

Then:

1. Install this integration and add your xyOps server.
2. Create an API key in xyOps. The import may bring over the Cronicle keys, but a new key with only the privileges you need is cleaner.
3. Point dashboards and automations at the new entities. They keep the Cronicle integration's attribute names: `sensor.cronicle_recent_jobs` becomes `sensor.xyops_recent_jobs`, `binary_sensor.cronicle_scheduler` becomes `binary_sensor.xyops_scheduler`, and so on.
4. Replace `cronicle.run_event` with `xyops.run_event`. It needs `config_entry_id`, and the response holds `job_id` (one ID) instead of `job_ids`.
5. Replace automations listening to the `cronicle_job_completed` and `cronicle_job_failed` events with the [triggers](#triggers).
6. Remove the Cronicle integration once nothing uses it.

Cronicle's multiplexed events become workflows in xyOps. Their runs on each server show up as separate jobs, as before.

## Known limitations

- The next run ignores the **every Nth** modifier, because xyOps keeps its counter internally. It honours schedules, intervals, single shots, blackouts and ranges.
- Jobs that start and finish between two polls do not show as running, but they do show in Recent jobs and fire the triggers.
- Triggers only fire for jobs that finish while Home Assistant runs; jobs that finished while it was down are not announced afterwards.
- Renaming an event in xyOps reloads the integration once, so the entity names follow.

## Troubleshooting

- **Could not reach xyOps**: check the host and port, open `http://<host>:5522` from another device, and make sure no firewall blocks Home Assistant.
- **xyOps rejected the API key**: the key was deleted or disabled. Create a new one and enter it when Home Assistant asks, or use **Reconfigure**.
- **xyOps refused the request**: the key lacks a privilege. See [API key](#api-key).
- **A server shows as not connected**: check its xySat service, for example with `sudo systemctl status xysat`.
- **Next run is empty**: the scheduler is paused, the event is disabled, or the event has no schedule.

Download diagnostics from the integration's menu to look closer. The API key, addresses, scripts and job texts are left out.

## Removal

1. Go to **Settings** > **Devices & services**, open **xyOps**, and choose **Delete** from the menu.
2. For HACS installs, remove xyOps in HACS. For manual installs, delete `config/custom_components/xyops`.
3. Restart Home Assistant.
4. Delete the API key in xyOps if nothing else uses it.

## Development

```shell
python -m pip install pytest pytest-cov ruff pytest-homeassistant==2026.12.2
python -m ruff check custom_components tests
python -m ruff format --check custom_components tests
python -m pytest -q --cov=custom_components/xyops
```

## License

[MIT](LICENSE)
