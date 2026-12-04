# Heat Pump Supply Temperature Optimizer

A configurable Home Assistant integration that advises how far to lower a heat
pump's weather-compensated supply temperature. It starts with a price request,
lets Efficiency add trim, then applies shared comfort, capacity, hydraulic and timing
limits. **It does not send commands to the heat pump, pumps, TRVs or relays.**

The integration is independent of heat-pump manufacturer. Source entities,
heating-mode values, curve rounding, equipment limits, room list and model
coefficients are configured locally. Repository updates never contain a user's
room names, entity mappings, history or calibration profile.

## Concept and how it works

A weather-compensated heating curve sets the baseline supply-water temperature
from the outdoor temperature. Cooler water can make a heat pump more efficient,
provided the heating system can still deliver enough heat to keep rooms comfortable.
The optimizer uses the configured curve as its starting point and recommends a
downward adjustment when conditions allow.

1. **Electricity cost.** With a calibrated heat-demand and efficiency model,
   the optional price method uses tariffs, weather and any configured solar
   forecast to compare the estimated cost of producing heat now with the typical
   cost over the next six hours. It can request a reduction when heat is relatively
   expensive now.
2. **Efficiency.** Once the current reduction is in effect, Efficiency checks
   room shortfall and the return-temperature gap. It can add a degree above the
   current reduction when the readings support it. It can withdraw its own trim
   while retaining the Price request.
3. **Final advice.** Every quarter hour, the optimizer applies room comfort,
   heat-pump capacity, hydraulic readiness and timing checks to the combined
   request. Changes normally happen in 1°C steps and respect the configured
   minimum target. Home Assistant shows the **Final reduction**, **Advised target**
   and the reason for the advice. Any equipment control is handled by an external
   automation.

## Requirements and status

- Home Assistant **2026.11.0 or newer**; this beta is tested with 2026.11.0 and Python 3.14.
- A calibrated heat-output power sensor and a dedicated heat-pump electricity sensor.
- Primary flow and both return-temperature measurements for efficiency trim.
- At least one room with a setpoint and actual temperature.
- Price optimization additionally needs a configured demand/COP model, current
  tariff, price forecast, weather forecast and household import power.
- PV and other heating sources are optional. If PV is configured, its forecast
  must be available to complete price forecasts.
- The generated **Forecast** tab uses the existing ApexCharts Card. Every graph
  outside Forecast uses native HA history/statistics cards.

This is **2.0.0-beta.15**.

## Installation

### Add the repository manually in HACS

1. In HACS, add `https://github.com/Thors161/heatpump-supplytemp-optimizer` under
   **Custom repositories** and select **Integration** as the category.
2. Download the integration and restart Home Assistant.
3. Open **Settings → Devices & services → Add integration** and search for
   **Heat Pump Supply Temperature Optimizer**.
4. Configure source entities and rooms, or choose **Import local profile**.

### Copy the integration files manually

1. Copy `custom_components/heatpump_supplytemp_optimizer/` to the HA configuration directory,
   keeping that directory structure. No package YAML or custom Jinja files are needed.
2. Restart Home Assistant, then go to **Settings → Devices & services → Add integration**
   and search for **Heat Pump Supply Temperature Optimizer**.
3. Leave equipment-command automations unchanged while reviewing the advice.

The integration starts with its master and price switches **off** on first setup.
Later choices are restored across restart. There is no direct equipment-control
service, MQTT publisher or hidden actuator path in this integration.

If you installed an earlier beta under the `heatpump_optimizer` domain, set up a
new integration entry after installing `heatpump_supplytemp_optimizer`. Update
any automations and dashboards that reference the earlier entry's entities.

## Configuration

Setup groups inputs into Heat pump, Hydraulics, Environment and Electricity.
Optional selectors may be left empty. Missing configured inputs remain visible
in diagnostic reasons; startup sensor availability is retried automatically.
On update, Home Assistant removes the retired secondary-flow mapping from saved
integration entries. Remove that mapping from older profiles before importing them.

| Group | Inputs |
|---|---|
| Heat pump | Heat output, electrical power, optional backup-heater power, supply, primary return, primary flow, compressor frequency, heating-mode state, optional actual target, reported shift and defrost state |
| Hydraulics | Secondary return temperature |
| Environment | Separate curve and local outside temperatures; optional weather, ventilation heat-pump electricity and stove temperature |
| Electricity | Optional household import/export power, PV power and current tariff; required when their price-forecast function is used |

Supported units are checked explicitly:

- Temperature: °C, °F or K, normalized to °C.
- Power: W, kW or MW, normalized to kW. Signed thermal power is preserved.
- Flow: L/min, m³/h, L/h or L/s, normalized to L/min.
- Electricity price: EUR/kWh, €/kWh, EUR/MWh, €/MWh or ct/kWh.
- Compressor frequency: Hz.

Unknown units are not guessed. Climate temperatures use the climate unit, or
HA's configured temperature unit when the climate state omits it.

Configure the cold and warm outside/water points, minimum target, maximum
reduction and capacity threshold. Curve rounding can be `ceil`, `nearest` or
`none` in Advanced parameters. The output reduction remains an integer and the
advised target reflects the achievable integer shift without crossing the floor.
The curve uses its dedicated outside sensor; forecasts and COP use the local
outside sensor. No offset between those two probes is added to weather forecasts.

Configure explicit values meaning space heating and DHW, for example `Room` and
`Tank`. An optional fallback assumes DHW if the outlet exceeds 40°C **only when
the explicit mode is unknown**. It is off by default.

### Rooms

Use the integration's **Configure** options to add, edit or remove any number of
rooms. Each room has a stable internal ID, display name, inclusion switch,
extra allowed shortfall and maximum shortfall rise. Select either:

- one climate entity with `current_temperature` and `temperature` attributes; or
- two separate actual-temperature and setpoint entities.

The room count is the length of this list. There is no separate count to keep in
sync. Names can change without changing a room's identity or recorded history.

`adjusted shortfall = max(0, setpoint − actual − allowance)`

Allowances range from 0–2°C in 0.1°C steps and apply all day. The optional
maximum shortfall rise ranges from 0–10°C/h in 0.1°C/h steps. With the default
of 0, the adjusted shortfall passes through as calculated. At 1°C/h it can
rise by up to 0.5°C in 30 minutes, whether a setpoint increased or a room cooled.
Decreases apply immediately. The last limited value is restored after restart
without counting downtime toward allowed growth.

The largest limited shortfall among included rooms feeds the efficiency checks,
shortfall trend and shared comfort protection. The demand model still uses actual
room temperatures. The Comfort dashboard shows both values for each room.
An off climate room contributes zero shortfall. A missing included room invalidates
comfort/forecast inputs; an excluded room does not veto comfort checks. Available
actual temperatures of all configured rooms remain eligible for the indoor mean.

### Model calibration

The Model page accepts a JSON object. Included defaults are **uncalibrated
engineering examples**, not a model fitted to a typical home. Price reduction
cannot be enabled until `confirmed` is true. Efficiency-only operation does not
need a confirmed price model.

House heat demand is:

```
max(0, heat_loss * (indoor - outside)
       - solar_gain * PV_kW - stove_gain * stove_proxy - background_gain)
```

COP is an effective-Carnot estimate with configurable `cop_b0`…`cop_b3` and
training bounds. The model's load limits and equipment comparison load can be
configured. Extrapolation is flagged. Optional ventilation heat is allocated
once, to reduce the heat pump's share; stove gains affect total house demand.
Wind is optional forecast metadata; the current model does not add a wind/rain
term unless a future separately validated model implements it.

Existing local calibration can be imported; do not reuse another home's fitted
coefficients or call the forecast an equal-comfort savings measurement.

### Forecast adapters

**Zonneplan**: the selected tariff entity's `forecast` attribute has intervals
with `start_date`, `end_date` and `price_tax_included.amount`; the amount is divided
by 10,000,000 to obtain EUR/kWh. The numeric current tariff is converted using its
reported unit independently. Quarter-hour and hourly covering intervals both work.

**Generic prices**: select `generic` and configure the attribute/key names in
Advanced parameters. Default format (prices already EUR/kWh):

```json
[{"start":"2026-01-15T12:00:00+00:00", "end":"2026-01-15T12:15:00+00:00", "price":0.30}]
```

**Forecast.Solar**: select one forecast sensor from each installation. Its config
entry is resolved through HA's entity registry and queried via the read-only
`forecast_solar.get_forecast` action. Responses use hourly `wh_period` values.

**Generic solar**: select `generic` and select source entities whose `forecast`
attribute contains hourly power intervals:

```json
[{"start":"2026-01-15T12:00:00+00:00", "end":"2026-01-15T13:00:00+00:00", "power_kw":1.5}]
```

For generic solar, provide explicit zero-power intervals for known night hours;
a completely empty provider is incomplete. Current PV has a ten-minute fallback
using its last real reading and original timestamp. At night an unavailable PV
reading is treated as zero without refreshing the cache timestamp.

Import/export household power is used to estimate background load and PV
available to the heat pump. It is not substituted for dedicated compressor
electricity in COP. Export value is import tariff minus the configured discount.
Negative prices and export opportunity costs are retained.

## Decisions and restart handling

- Normal decisions run at :00/:15/:30/:45. Only the Advisor, Price and Efficiency enable switches cause
  immediate decisions. Price uses a forecast whose first slot matches the
  decision quarter. At a boundary the coordinator waits for an in-progress
  refresh and can refresh even if the previous quarter was fetched seconds ago.
  Source/forecast/number updates do not move the held shift.
- Reductions progress from the last final shift by one degree, with a minimum
  of 25 minutes between steps. At a decision, a tighter target floor can cut
  the shift immediately. That change starts the 25-minute timer, and further
  increases begin from the floor-limited shift.
- The combined request starts with the price reduction and adds any Efficiency
  trim. When Price drops below the reduction in effect, Efficiency can take over
  the remainder with a room shortfall up to and including the configured recovery
  threshold. Adding a new degree still requires the tighter room margin. Both
  actions require the gap, readiness and shortfall-trend checks to pass. A handoff keeps the same
  target and step timer. For example, if Price drops to zero while a 3°C
  reduction is in effect, Efficiency can hold those 3°C. Otherwise the usual
  recovery and step rules apply. The addition is saved across restarts. A rising Price request
  can absorb an existing addition, leaving the combined request at the larger of its previous total and the new Price request
  before any new Efficiency adjustment. **Efficiency request** shows the stage
  total when Efficiency is enabled. **Efficiency addition** shows its extra degrees.
  The forecast still compares the original heating curve with an Efficiency
  curve. The Efficiency curve uses only the addition from the last decision.
- Efficiency uses Final advice as its operating point and keeps the rolling
  return-gap history through ordinary shift and weather changes. Compressor
  stops outside defrost and invalid heating inputs can still interrupt
  observations. The optional actual heat-pump target is available for display
  and history.
- Map the optional **Reported shift** input to the equipment's signed curve
  shift. Unitless values are interpreted as degrees Celsius. During space
  heating, a mismatch pauses Efficiency adjustments and excludes new gap samples.
  The confirmation state changes from `waiting` to `not_applied` after the
  **Shift confirmation grace period**, which defaults to five minutes. Price
  continues independently, and the shared safeguards still control the final
  advice. Without a readback input, Efficiency assumes Final advice is applied.
- Settings includes independent **Enable comfort protection** and **Enable frequent defrost protection** switches, both on by default. Status changes immediately and final advice responds at the next decision. Room timers and defrost starts continue to be tracked while disabled. Editing the comfort threshold restarts its qualification timer.
- Shared comfort protection requests zero after the shortfall used by the optimizer reaches the configured **Comfort shortfall threshold** (default 0.5°C, range 0.1–2.0°C) for
  30 minutes; release needs ten minutes below that level. Missing rooms are
  also explicitly rejected by the decision rules. If the curve outside probe
  becomes unavailable, the absolute target is unavailable. Shared protections
  can still step the shift toward zero.
- Capacity protection compares the current modeled heat-pump share with the
  configured capacity in kW. It needs a confirmed model and current demand inputs.
  It works with Price disabled or an incomplete six-hour tariff forecast.
- Efficiency backs off its own trim when the current return gap is at or below its low
  limit. More trim requires the lowest eligible gap over 30 minutes to reach
  the high limit.
- During DHW, the advisor holds the last space-heating shift and its Price and
  Efficiency contributions. Scheduled Tank decisions show **Paused for DHW**.
  A pump-reported shift of zero during Tank mode leaves the held advice intact.
  On return to Room, an external shift automation can reapply that advice;
  the optimizer resumes evaluation at the next scheduled decision. The usual
  readiness checks and step timers apply. Advisor Off still clears advice.
- Hydraulic hold is bounded to 30 minutes and is not extended by repeated checks.
- Frequent defrost protection is shared by Price and Efficiency. Map a **Defrost
  state** sensor under **Heat pump** and set **Minimum defrost interval** in the
  dashboard's **Settings** tab. The sensor may report `Active`/`Inactive` or
  `on`/`off`. The setting defaults to **0 minutes**, which disables protection.
  When two observed starts are less than the configured interval apart, the
  safeguard requests zero reduction. It clears once there has been no new start
  for that interval. A single observed start leaves the safeguard off. Advice
  moves toward zero using the usual one-degree steps and 25-minute minimum.
- **Compressor short-cycle protection** counts observed space-heating starts
  from the mapped compressor-frequency sensor. Advice shows starts in the last
  hour, the most recent measured interval from one start to the next, and
  protection status. DHW, reported defrost, and missing readings interrupt cycle
  measurement. With a defrost sensor mapped, confirmation waits one minute for
  its report. **Minimum compressor cycle** in Settings defaults to **30 minutes**.
  A shorter cycle requests zero combined Price and Efficiency reduction for
  one hour from that start, using the usual advice steps toward the original
  heating-curve target. Set **0 minutes** to disable protection and keep the count.
- **Defrost pause** means Efficiency holds its addition and keeps recent
  return-gap readings while the defrost sensor reports active. Sampling resumes
  when defrost ends and eligible heating returns. If heating is still paused,
  Efficiency preserves the window for up to 60 seconds after defrost ends.
  With a mapped defrost sensor, a compressor stop pauses sampling immediately
  and allows up to 60 seconds for the active defrost signal to arrive. DHW
  clears space-heating observations.
  After a longer pause, **Warming up** means Efficiency needs more eligible
  readings before it can add trim. Frequent-defrost protection holds back advice
  while eligible heating between cycles continues to count. An already-ready
  window can count observed minutes during the current defrost.
  Readiness requires 24 observed minutes in
  the last 30, including observed defrost pauses retained in the window.
  At least five actual gap readings and a recent eligible reading are required.
  Minutes spent waiting for shift confirmation add no gap readings.
- Settings, method levels, held targets, change times, cache timestamps and matched
  pre-quarter predictions are stored in one integration-owned HA storage record.
- There are no extra `input_*` helpers or legacy cumulative-COP statistics.
- Observations use bounded in-memory windows, with selected samples restored.
  Power integration never bridges an outage; restart/DHW partial quarters are
  excluded. Observation/comfort timers rebuild after restart, as the package did.

Measured COP is the ratio of paired signed thermal/electrical power integrals
over 30 minutes, with 95% coverage and at least 0.025 kWh electricity. It includes
negative defrost heat and compressor pauses, and excludes DHW. Compressor
frequency gates efficiency observations, not measured full-cycle COP.

## Dashboard

Press the integration's **Export dashboard** button. It writes
`heatpump_supplytemp_optimizer_dashboard_<entry_id>.yaml` inside the HA configuration folder.
The button's attributes show the exact filename. Create a dedicated dashboard,
open its raw configuration editor and paste the file contents. The exported JSON
is valid YAML. The export does not overwrite an existing dashboard.

Tabs: **Advice · Savings · Price · Efficiency · Comfort · Forecast · History · Settings**.
Advice shows the last decision time and, when a reduction step is pending, the
earliest scheduled step if conditions persist. Active capacity and frequent
defrost protections show the measured interval or modeled demand alongside its
limit. Comfort identifies the included room(s) with the largest limited shortfall.
The Efficiency timeline aligns heating mode, mapped defrost activity, shift
confirmation and readiness with compressor-frequency history. Price displays
the live heat-cost premium to four decimals beside the live price request.
The Advice tab shows Price at the last decision, the Efficiency addition, the
combined request, the reduction after protections and the final advice. The history chart shows all five values.
Yellow marks the advisor and final advice, purple marks price, green marks efficiency,
and red marks protections. Gray identifies the combined subtotal and baseline. Heating-target tiles show the baseline recorded at the decision,
the advised target and the reported heat-pump target when their readings are available.
The Shift confirmation section compares signed advised and reported shifts, with both plotted in target history.
The exporter resolves actual registered entity IDs, including user renames and
multiple instances. Re-export after adding/removing rooms or renaming entities.
Large room graphs are split into groups of eight for native HA card limits.
Return gap is fixed at −10°C to +10°C. Forecast charts and daily Savings bars use ApexCharts. Other graphs are native. Graph history starts when the entities are installed.

### Savings

Savings compares the same **measured space heat** at the original weather curve and at
the final shift after Price, Efficiency and protections. The two modeled COP and
EUR/kWh-heat lines use the COP model at each target. The actual lines use measured
thermal and electrical energy. Each point is a ratio of quarter-hour totals.

Daily bars compare actual electricity with the estimated electricity at the original
curve. To cancel COP model bias, original compressor electricity is measured compressor
electricity multiplied by modeled combined COP divided by modeled original COP.
The estimate equals actual consumption at zero shift. Backup electricity is carried
on both sides. Defrost and non-producing intervals carry their measured electricity
on both sides and retain signed measured heat. Each side is priced using the observed
import tariff and displaced solar exports. Signed cumulative kWh and EUR savings
start with the first matched quarter and persist across restarts. These estimate
the effect of water temperature for the same heat, excluding load-shifting savings.

The coverage table shows matched hours for each local day. At quarter end the integration uses the valid
space-heating seconds with a confirmed model, heat, power, weather-curve temperature,
local temperature and pricing data. A partial quarter contributes its observed energy
and cost directly, with no scaling or minimum coverage. Solar production also requires household
load data. Restart gaps, time in DHW and mismatched nonzero shifts are excluded.
With no readback mapping the comparison uses the final advised shift and identifies
that basis on the tab. A missing configured readback makes that interval unmatched.

## Migrating an existing package

1. Keep the old package files and configuration as a rollback. The integration
   does not uninstall the package or alter an existing command automation.
2. Export a **private** profile outside this repository:
   `python tools/export_package_profile.py --package-root /path/to/package --output /private/profile.json`
   An optional `--state-file` accepts a local JSON map of helper entity IDs to
   values, so current thresholds and allowances can be imported.
3. Install this integration and choose **Import local profile**. The existing
   mappings, curve and fitted coefficients stay local. The integration's source
   repository never includes this generated file.
4. Compare the new advisory sensors. New entities use the generic
   `heatpump_supplytemp_optimizer` domain. Update any references to old helper IDs.
5. When deliberately switching an external command automation, use the actual
   registered **Final reduction** sensor and **Advisor enabled** switch. A positive
   reduction still means lowering temperature; the MQTT topic/sign is equipment
   specific and remains outside this integration.

The new integration is advisory. Installing it does not itself migrate, enable or
retarget the existing equipment-control automation. Removing the integration and
restoring the old files/automation references provides rollback.

## Development and GitHub releases

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-test.txt
.venv/bin/python -m pytest
```

For offline testing, `pip download` the requirements on a matching platform,
then install with `--no-index --find-links /path/to/wheels`. A source-only Python
dependency may also need setuptools and wheel available during the offline build.

If you fork or transfer the repository, run `python tools/prepare_repository.py YOUR_GITHUB_USER`
(or use the organization name with `--maintainer YOUR_GITHUB_USER`) to update the
manifest's repository URLs and code owners. Before tagging a GitHub release, run
`python tools/check_repository.py --release`, then the test suite. GitHub Actions
uses Hassfest to validate the integration and HACS to validate the custom repository.

The repository intentionally omits private profiles, HA `.storage`, source data,
reports, logs and user-specific calibration. Diagnostics expose input-role names,
counts and coarse state only, not raw room names or entity IDs.

License: MIT.
