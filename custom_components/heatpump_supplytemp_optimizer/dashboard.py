"""Generate a dashboard from registered integration entity IDs."""
import json


PRICE, EFFICIENCY, PROTECTION, MASTER = "#8b5cf6", "#22a447", "#e54848", "#eabf12"
MEASURED, BASELINE, REFERENCE = "#3b82f6", "#8b949e", "#b8a5d9"
DEMAND, VENTILATION, SOLAR = "#64748b", "#38bdf8", "#db812b"

# A sensor keeps its meaning when it appears on another tab or card type.
COLORS = {
    **dict.fromkeys(("enabled", "decision", "effective_reduction", "target_temperature", "advised_shift"), MASTER),
    **dict.fromkeys(("price_enabled", "price_state", "price_reduction", "decision_price_reduction",
                     "heat_cost_premium_6h", "current_heat_cost", "import_price"), PRICE),
    **dict.fromkeys(("efficiency_enabled", "efficiency_reason", "efficiency_addition", "predicted_cop",
                     "efficiency_curve_temperature", "efficiency_heat_cost_difference", "efficiency_gap_min_30m",
                     "eligible_heating", "observations_ready", "shift_confirmation"), EFFICIENCY),
    **dict.fromkeys(("comfort_enabled", "defrost_enabled", "comfort_shortfall", "estimated_capacity_reached",
                     "defrost_protection", "compressor_protection", "protected_reduction", "limited_room_deficit"), PROTECTION),
    **dict.fromkeys(("combined_reduction", "decision_baseline", "original_curve_heat_cost", "original_curve_cop",
                     "max_room_deficit", "gap_low", "forecast", "export_dashboard", "refresh_forecast"), BASELINE),
    "reference_heat_cost": REFERENCE, "export_price": REFERENCE, "gap_high": "#bcc7ce",
    "adjusted_room_deficit": "#ad9d94", "secondary_return": VENTILATION, "pv_power": SOLAR,
    "predicted_heating_power": DEMAND,
}


def build_dashboard(entities, rooms, *, defrost_entity=None):
    if defrost_entity:
        entities = {**entities, "defrost_activity": defrost_entity}
    def entity(key):
        return entities[key]
    def heading(title):
        return dict(type="heading", heading=title, heading_style="title")
    def tile(key, name):
        result = dict(type="tile", entity=entity(key), name=name, grid_options={"columns":6,"rows":2})
        result["color"] = COLORS.get(key, MEASURED)
        if key in ["comfort_shortfall", "defrost_protection", "compressor_protection"]:
            result["state_content"] = ["status"]
        if key in ["enabled", "price_enabled", "efficiency_enabled", "comfort_enabled", "defrost_enabled"]:
            result["features"] = [{"type":"toggle"}]
        return result
    def text(content):
        return dict(type="markdown", content=content)
    def section(title, *cards):
        return dict(type="grid", cards=[heading(title), *cards])
    def view(title, path, sections):
        return dict(title=title, path=path, type="sections", max_columns=2, sections=sections)
    def series_rows(rows):
        return [dict(entity=entity(key), name=name, color=color[0] if color else COLORS.get(key, MEASURED))
                for key, name, *color in rows]
    def history(title, rows, **extra):
        return dict(type="history-graph", title=title, hours_to_show=24,
            entities=series_rows(rows),
            grid_options={"columns":"full","rows":5}, **extra)
    def reasons(*rows):
        return text("\n\n---\n\n".join("**"+name+":** `{{ states('"+entity(key)+"') }}`\n\n{{ state_attr('"+entity(key)+"','description') or 'Waiting for a diagnostic state.' }}" for key,name in rows))
    def editable(title, rows):
        return dict(type="entities", title=title, show_header_toggle=False,
                    entities=[dict(entity=entity(key),name=name) for key,name in rows])
    decision_card = reasons(("decision", "Decision"))
    decision_card["content"] += """
{% set at = state_attr('DECISION', 'decision_at') %}
{% set next = state_attr('DECISION', 'next_step_at') %}
{% if at is number %}Evaluated {{ at | timestamp_custom('%a %H:%M', true) }}.{% endif %}
{% if next is number %}Earliest scheduled step if still requested: {{ next | timestamp_custom('%a %H:%M', true) }}.{% endif %}""".replace("DECISION", entity("decision"))

    def active_detail(key, content):
        return dict(type="conditional", conditions=[dict(condition="state", entity=entity(key), state="on")],
                    card=text(content.replace("PROTECTION", entity(key))))

    timeline = [("heating_mode", "Heating mode")]
    if defrost_entity:
        timeline.append(("defrost_activity", "Defrost activity"))
    timeline.extend([("shift_confirmation", "Shift confirmation"), ("eligible_heating", "Eligible heating"),
                     ("observations_ready", "Efficiency ready")])
    controls = [tile("enabled","Advisor"),tile("price_enabled","Price reduction"),tile("efficiency_enabled","Efficiency trim")]
    advice = view("Advice", "advice", [
        section("Last decision", tile("decision_price_reduction","Price at last decision"),
            tile("efficiency_addition","Efficiency addition"),
            tile("combined_reduction","Combined request"),
            tile("protected_reduction","After protections"),
            tile("effective_reduction","Final advice now"), decision_card),
        section("Heating targets", tile("decision_baseline","Baseline at decision"),
            tile("target_temperature","Advised target"),tile("actual_target","Actual heat pump"),
            tile("forecast","Forecast")),
        section("Shift confirmation", tile("advised_shift","Advised shift"),
            tile("reported_shift","Reported shift"), tile("shift_confirmation","Confirmation")),
        section("Controls & decisions", *controls, reasons(("price_state","Live Price"),("efficiency_reason","Efficiency"))),
        section("Shared protections now",
            tile("comfort_shortfall","Comfort protection status"), tile("estimated_capacity_reached","Estimated capacity reached"),
            tile("defrost_protection","Frequent defrost protection status"),
            tile("compressor_protection","Compressor short-cycle protection"),
            tile("compressor_starts_last_hour","Compressor starts in the last hour"),
            tile("compressor_cycle_interval","Latest compressor cycle interval"),
            tile("hydraulics_ready","Hydraulic history ready"),
            tile("heating_mode","Heating mode"), tile("local_outdoor","Local outside temperature"),
            active_detail("estimated_capacity_reached",
                "Modeled heat-pump demand **{{ state_attr('PROTECTION', 'demand_kw') | round(2) }} kW** · "
                "Capacity limit **{{ state_attr('PROTECTION', 'capacity_kw') }} kW**"),
            active_detail("defrost_protection",
                "Last two defrost starts **{{ state_attr('PROTECTION', 'interval_minutes') | round(1) }} min** apart · "
                "Minimum interval **{{ state_attr('PROTECTION', 'minimum_minutes') }} min**"),
            history("Shared protection history", [
                ("comfort_shortfall","Comfort protection active"), ("estimated_capacity_reached","Estimated capacity reached"),
                ("defrost_protection","Frequent defrost protection active"),
                ("compressor_protection","Compressor short-cycle protection active"),
                ("hydraulics_ready","Hydraulic history ready"),
                ("heating_mode","Heating mode")])),
        section("Reduction history",history("Temperature reductions",[
            ("decision_price_reduction","Price at last decision"),("efficiency_addition","Efficiency addition"),("combined_reduction","Combined request"),
            ("protected_reduction","After protections"),("effective_reduction","Final advice")])),
        section("Target history",history("Heating targets",[("decision_baseline","Baseline at decision"),("target_temperature","Advised target"),("actual_target","Actual heat pump")]),
            history("Shift", [("advised_shift","Advised shift"), ("reported_shift","Reported shift")])),
        section("State history",history("Decision states",[("decision","Decision"),("price_state","Price"),("efficiency_reason","Efficiency")]),
            history("Controls & forecast",[("enabled","Advisor"),("price_enabled","Price"),("efficiency_enabled","Efficiency"),("forecast","Forecast")]))])
    def plotly_chart(title, unit, traces, *, xaxis, **layout):
        return dict(type="custom:plotly-graph", title=title, entities=traces,
                    time_zone="server", refresh_interval=60,
                    config={"displayModeBar":False,"scrollZoom":False,"doubleClick":False},
                    extended_touch_support={"pinch_to_zoom":False,"double_tap_drag_to_zoom":False,"hold_to_scan":True},
                    layout=dict(height=280, margin={"l":55,"r":15,"t":8,"b":56},
                                dragmode=False, xaxis={**xaxis,"fixedrange":True},
                                yaxis={"title":{"text":unit},"fixedrange":True},
                                legend={"orientation":"h","y":-.22}, **layout),
                    grid_options={"columns":"full","rows":6})

    def daily_bars(title, field, unit):
        series = []
        ledger = json.dumps(entity("saved_kwh"))
        days = """$ex {
  const date = new Intl.DateTimeFormat("sv-SE", {
    timeZone: hass.config.time_zone, year: "numeric", month: "2-digit", day: "2-digit"
  }).format(new Date(Date.now()));
  const today = Date.parse(date + "T00:00:00Z");
  return Array.from({length: 7}, (_, i) => new Date(today + (i - 6) * 86400000).toISOString().slice(0, 10));
}"""
        for side, name, color in (("baseline", "Original curve · estimated", BASELINE),
                                  ("actual", "Actual", MEASURED)):
            series.append(dict(entity="", name=name, type="bar", marker={"color":color},
                x=days, y=(f'$ex get(".x").map(day => hass.states[{ledger}]?.attributes?.days?.[day]'
                           f'?.{side}_{field} ?? null)'),
                hovertemplate=f"%{{x}}<br>%{{y:.2f}} {unit}<extra>{name}</extra>"))
        chart = plotly_chart(title, unit, series, barmode="group",
                             xaxis={"type":"category","autorange":True})
        chart["raw_plotly_config"] = True
        return chart

    coverage = """{% set days = state_attr('LEDGER','days') or {} %}
**Matched space heating** · shift basis: {{ state_attr('LEDGER','shift_basis') or 'waiting' }}

| Local day | Matched hours |
|:--|--:|
{% for offset in range(6,-1,-1) %}{% set date = (now().date() - timedelta(days=offset)).isoformat() %}| {{ date }}{{ ' (partial today)' if offset == 0 else '' }} | {{ (days.get(date,{}).get('quarters',0) / 4) | round(2) }} |
{% endfor %}
Bars compare only these hours. DHW, missing readings and unverified shifts leave gaps."""
    savings = view("Savings", "savings", [
        section("Estimated savings for the same delivered heat",
            tile("saved_kwh","Electricity saved"), tile("saved_eur","Electricity cost saved"),
            text("Signed totals since installation. The original curve estimates the electricity needed "
                 "for the same measured space heat. Actual cost includes imported power and solar export value.")),
        section("Matched space-heating quarters",
            history("COP", [("original_cop","Original curve · modeled",BASELINE),
                            ("combined_cop","Combined target · modeled",MASTER),("actual_cop","Measured",MEASURED)]),
            history("Heat cost · EUR/kWh heat", [("original_unit_cost","Original curve · modeled",BASELINE),
                    ("combined_unit_cost","Combined target · modeled",MASTER),("actual_unit_cost","Actual",MEASURED)])),
        section("Daily comparison", daily_bars("Electrical energy · kWh","kwh","kWh"),
                daily_bars("Electricity cost · EUR","eur","EUR"), text(coverage.replace("LEDGER",entity("saved_kwh"))))])
    price = view("Price","price",[
        section("Price decision",tile("heat_cost_premium_6h","Live heat-cost premium"),tile("price_reduction","Live price request"),
            tile("current_heat_cost","Heat cost now"),tile("reference_heat_cost","Next 6h median"),tile("effective_reduction","Final advice"),
            reasons(("price_state","Live Price"),("decision","Last decision"))),
        section("Heat costs",history("Estimated heat costs · EUR/kWh heat",[("current_heat_cost","Heat cost now"),("reference_heat_cost","Next 6h median"),("original_curve_heat_cost","Original curve")]),
            tile("efficiency_heat_cost_difference","Estimated efficiency difference"),text("Cost differences are model estimates per kWh of heat, not measured total savings.")),
        section("Electricity & solar",history("Electricity value · EUR/kWh",[("import_price","Import price"),("export_price","Export value")]),
            history("PV production · kW",[("pv_power","PV used by advisor")]),tile("other_load","Other household load")),
        section("COP & calculation inputs",history("Predicted & measured COP",[("original_curve_cop","Original curve"),("predicted_cop","Efficiency curve"),("measured_cop_30m","Measured, 30 min")]),
            tile("efficiency_curve_temperature","Efficiency curve"),
            text("{% set f=state_attr('"+entity("forecast")+"','result') or {} %}**Forecast problems:** {{ f.get('problems',[])|join(', ') or 'none' }}\n\n**PV source:** {{ f.get('pv_source','unknown') }}"))])
    def room_graphs(title, prefix, *, included_only=False):
        colors = ["#ce853a", "#3887c9", "#aa83c5", "#d676a3", "#2a9d8f", "#718096", "#617eae", "#a99e5b"]
        rows = [(prefix+room["id"], room["name"], colors[i % len(colors)]) for i, room in enumerate(rooms)
                if not included_only or room.get("enabled", True)]
        # Native history cards support at most eight entities.
        return [history(title+(f" · {i//8+1}" if len(rows)>8 else ""), rows[i:i+8])
                for i in range(0, len(rows), 8)]
    comfort = view("Comfort", "comfort", [
        section("Room comfort",
            tile("comfort_shortfall","Comfort protection status"), tile("limited_room_deficit","Maximum shortfall used"),
            text("""{% set maximum = states('SHORTFALL') %}
{% set rooms = state_attr('SHORTFALL', 'limiting_rooms') or [] %}
{% if not is_number(maximum) %}Waiting for included room readings.
{% elif rooms %}**Largest limited shortfall:** {{ rooms | join(', ') | e }} · {{ maximum | float | round(2) }} °C
{% else %}Included rooms have no shortfall.{% endif %}""".replace("SHORTFALL", entity("limited_room_deficit"))),
            text("When enabled, protection requests zero reduction after 30 minutes at or above the configured threshold of {{ states('"+entity("comfort_threshold")+"') }} °C. It clears after 10 minutes below that threshold."),
            history("Maximum room shortfall", [
                ("max_room_deficit","Raw"), ("adjusted_room_deficit","After allowances"),
                ("limited_room_deficit","Used by optimizer")])),
        section("Adjusted shortfalls", *room_graphs("Room shortfalls after allowances", "room_shortfall_")),
        section("Shortfalls used by optimizer", *room_graphs("Room shortfalls used by optimizer", "room_limited_shortfall_", included_only=True),
            text("Configured rise limits slow increases. Decreases apply immediately. Off rooms show zero and missing readings appear as gaps."))])
    efficiency=view("Efficiency","efficiency",[
        section("Efficiency decision",tile("efficiency_addition","Efficiency addition"),tile("limited_room_deficit","Shortfall used by optimizer"),
            reasons(("efficiency_reason","Efficiency"),("decision","Shared decision"))),
        section("Return temperatures & gap",history("Return temperatures",[("primary_return","Primary return"),("secondary_return","Secondary return")]),
            history("Return gap · °C",[("return_gap","Current gap"),("efficiency_gap_min_30m","Eligible minimum"),("gap_high","High gap"),("gap_low","Low gap")],min_y_axis=-10,max_y_axis=10,fit_y_data=False)),
        section("Primary flow & trends",history("Primary flow · L/min",[("primary_flow","Primary flow")]),
            history("Return-gap change · °C",[("return_gap_change_30m","Change, 30 min")]),history("Shortfall change · °C",[("room_deficit_change_30m","Change, 30 min")])),
        section("Observation readiness",history("Heating and Efficiency · 24 hours", timeline),
            history("Compressor frequency · 24 hours", [("compressor_frequency","Compressor frequency")]),
            tile("heat_power","Heat output"))])

    def forecast_chart(title, unit, series):
        lines=[]
        forecast_entity = json.dumps(entity("forecast"))
        precision = 2 if unit.startswith("EUR/") else 1
        for key,name,color in series:
            generator="""$ex {
  const f = hass.states[FORECAST]?.attributes?.result;
  const start = vars.forecastStart ??= Date.now();
  const end = start + 21600000;
  vars.FIELD = [];
  if (!f?.complete || !Number.isFinite(Number(f.valid_until)) || start >= Number(f.valid_until) * 1000) return [];
  const points = (f.quarters ?? []).filter(q => q.FIELD != null)
    .map(q => [Number(q.start) * 1000, Number(q.FIELD)])
    .filter(([time, value]) => Number.isFinite(time) && Number.isFinite(value))
    .sort(([a], [b]) => a - b);
  if (!points.length) return [];
  const result = points.filter(([time]) => start <= time && time <= end);
  const previous = points.findLast(([time]) => time <= start);
  if (previous && start < previous[0] + 900000 && result[0]?.[0] !== start) {
    result.unshift([start, previous[1]]);
  }
  const coverageEnd = Math.min(end, points.at(-1)[0] + 900000);
  if (result.length && coverageEnd > result.at(-1)[0]) {
    result.push([coverageEnd, result.at(-1)[1]]);
  }
  vars.FIELD = result.map(([, value]) => value);
  return result.map(([time]) => new Date(time));
}""".replace("FIELD",key).replace("FORECAST",forecast_entity)
            lines.append(dict(entity="",name=name,type="scatter",mode="lines",
                line={"shape":"hv","width":2,"color":color},x=generator,y=f"$ex vars.{key}",
                hovertemplate=f"%{{x|%H:%M}}<br>%{{y:.{precision}f}} {unit}<extra>{name}</extra>"))
        lines.append(dict(entity="",name="Now",type="scatter",mode="lines",yaxis="y2",
                          x="$ex [new Date(vars.forecastStart), new Date(vars.forecastStart)]",
                          y=[0,1],line={"color":"#718096","dash":"dot","width":1},
                          showlegend=False,hoverinfo="skip"))
        chart = plotly_chart(title, unit, lines, xaxis={"type":"date","tickformat":"%H:%M"},
                             yaxis2={"range":[0,1],"overlaying":"y","visible":False,"fixedrange":True})
        chart.update(hours_to_show="6h",time_offset="6h")
        return chart
    table="""{% set f=state_attr('FORECAST','result') or {} %}
**Status:** {{ states('FORECAST') }}
**Problems:** {{ f.get('problems',[])|join(', ') or 'none' }}
**Next six hours:** {{ f.get('house_heat_energy_6h_kwh')|round(1) if is_number(f.get('house_heat_energy_6h_kwh')) else '—' }} kWh house heat;
{{ f.get('heatpump_heat_energy_6h_kwh')|round(1) if is_number(f.get('heatpump_heat_energy_6h_kwh')) else '—' }} kWh heat-pump share.
{% macro cell(v,n) %}{{ ('%.'~n~'f')|format(v|float) if is_number(v) else '—' }}{% endmacro %}
<table><thead><tr><th>Time</th><th>Import<br>EUR/kWh</th><th>PV<br>kW</th><th>Outside<br>°C</th><th>House<br>kW</th><th>Heat pump<br>kW</th><th>COP</th><th>Heat cost<br>EUR/kWh</th></tr></thead><tbody>
{% for q in f.get('quarters',[]) %}<tr><td>{{ q.start|timestamp_custom('%H:%M',true) }}</td><td>{{ cell(q.import_price,2) }}</td><td>{{ cell(q.pv_kw,1) }}</td><td>{{ cell(q.outdoor,1) }}</td><td>{{ cell(q.house_heat_demand_kw,1) }}</td><td>{{ cell(q.heat_demand_kw,1) }}</td><td>{{ cell(q.cop,1) }}</td><td>{{ cell(q.heat_cost,2) }}</td></tr>{% endfor %}
</tbody></table>""".replace("FORECAST",entity("forecast"))
    forecast=view("Forecast","forecast",[section("Quarter-hour forecast",
        forecast_chart("Heat demand · next six hours","kW",[("house_heat_demand_kw","House demand",DEMAND),("heat_demand_kw","Heat-pump share",MEASURED),("ventilation_contribution_kw","Ventilation contribution",VENTILATION)]),
        forecast_chart("PV production","kW",[("pv_kw","PV production",SOLAR)]),
        forecast_chart("Outside temperature","°C",[("outdoor","Outside temperature",MEASURED)]),
        forecast_chart("Import price","EUR/kWh",[("import_price","Import price",PRICE)]),
        forecast_chart("Estimated heat cost","EUR/kWh heat",[("heat_cost","Heat cost",PRICE)]),
        forecast_chart("Predicted COP","COP",[("cop","COP",EFFICIENCY)]),text(table))])
    def statistics(title, rows):
        return dict(type="statistics-graph",title=title,days_to_show=7,period="hour",chart_type="line",stat_types=["mean"],
                    entities=series_rows(rows),grid_options={"columns":"full","rows":5})
    past=view("History","history",[section("Matched space heating",statistics("Space-heating power · hourly",[("predicted_heating_power","Predicted heat"),("measured_heating_power","Measured matched heat")]),
        statistics("Targets · seven days",[("decision_baseline","Baseline at decision"),("target_temperature","Advised target")]),
        statistics("COP · seven days",[("predicted_cop","Predicted COP"),("measured_cop_30m","Measured COP")]),
        text("Power comparisons use predictions made before each complete quarter. DHW, startup partial quarters and invalid gaps are excluded. Predicted/measured power is thermal kW, not electrical power or measured savings."))])
    settings=view("Settings","settings",[
        section("🟡 Advisor controls",*controls,tile("refresh_forecast","Refresh forecast"),tile("export_dashboard","Export dashboard")),
        section("🔴 Comfort protection · both methods",tile("comfort_enabled","Enable comfort protection"),
            editable("Comfort protection threshold",[("comfort_threshold","Comfort shortfall threshold")]),
            editable("Extra allowed shortfall",[("room_allowance_"+r["id"],r["name"]) for r in rooms]),
            editable("Maximum shortfall rise",[("room_max_shortfall_rise_"+r["id"],r["name"]) for r in rooms]),
            text("The allowance is subtracted before limiting the rise. Set a room's rise limit to 0 to disable it. A limit of 1°C/h allows up to 0.5°C of increase in 30 minutes. The demand model uses actual room temperatures.")),
        section("🟢 Efficiency settings",editable("Hydraulic & comfort thresholds",[("gap_high","High gap"),("gap_low","Low gap"),("room_margin","Room margin for more trim"),("room_recovery","Room shortfall for recovery")]),
            editable("Shift readback",[("shift_confirmation_grace","Shift confirmation grace period")]),
            text("The 30-minute minimum eligible gap must reach the high limit for more trim. A current gap at or below the low limit backs off efficiency trim. A Price handoff allows shortfall up to and including recovery. Adding another degree requires the room margin. Require low < high and room margin < recovery.")),
        section("🔴 Frequent defrost protection",tile("defrost_enabled","Enable frequent defrost protection"),
            editable("Defrost timing",[("minimum_defrost_interval","Minimum time between starts")]),
            text("With a defrost sensor configured, two starts less than this many minutes apart request zero reduction. The protection clears after that many minutes without a new start. Set 0 to disable it.")),
        section("🔴 Compressor short-cycle protection",
            editable("Compressor timing",[("minimum_compressor_cycle","Minimum time between starts")]),
            text("A shorter space-heating cycle requests zero reduction for an hour. Set 0 to disable protection and keep counting observed starts.")),
        section("🟣 Price · fixed thresholds",text("Comparison: current heat cost minus the next-six-hour median.\n\n| Premium EUR/kWh heat | Request |\n|:--|--:|\n| ≤0.005 | 0°C |\n| >0.005 to 0.010 | 1°C |\n| >0.010 to 0.020 | 2°C |\n| >0.020 to 0.030 | 3°C |\n| >0.030 | 4°C |\n\nThe configured maximum and target floor still apply. Change source mappings, rooms, model, curve and export discount under the integration's configuration options.")),
        section("Shared timing",text("Normal decisions: :00/:15/:30/:45. Advisor and method switches trigger immediate decisions. Protection switches update status immediately and affect the next decision. One-degree steps are separated by at least 25 minutes. Comfort requires a shortfall of at or above the configured threshold for 30 minutes and clears after 10 minutes below that level. Hydraulic hold lasts at most 30 minutes. Settings and source changes take effect at the next normal decision."))])
    return dict(title="Heat Pump Optimizer",views=[advice,savings,price,efficiency,comfort,forecast,past,settings])

