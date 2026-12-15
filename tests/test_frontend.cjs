/* Source-only browser-like interaction contract. Never claimed as a real HA render. */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
// UX-OWNER-01 schema-bound coverage. Every accepted persisted owner field
// must be visible on precisely its owning logical object at Expert depth.
const configurationSource=fs.readFileSync(path.join(__dirname,
  "../custom_components/robotix_multicharge/configuration.py"),"utf8");
const uiSource=require("node:child_process").execFileSync(process.env.PYTHON||"python",[
  path.join(__dirname,"../scripts/dev.py"),"frontend"
],{encoding:"utf8",maxBuffer:4*1024*1024});
const groupSource=uiSource.slice(
  uiSource.indexOf("const MC_OWNER_GROUPS = {"),
  uiSource.indexOf("const MC_OWNER_NAMES = {")
);
assert.ok(groupSource.startsWith("const MC_OWNER_GROUPS = {"));
const scopeList=["controller","asset","charger"];
for(let index=0;index<scopeList.length;index++){
  const scope=scopeList[index];
  // Static schema completeness only; functional visibility/edit/save is
  // exercised by the owner journeys below and the installed/browser suite.
  // Match a single declaration by its owner, independent of helper names.
  const sourceMatches=[...configurationSource.matchAll(
    /_allowed\(\s*(?:ctl|source)\s*,\s*\(([^()]*)\)\s*,\s*"(controller|asset|charger)"\s*\)/g
  )].filter(match=>match[2]===scope);
  assert.equal(sourceMatches.length,1,"One declared schema for "+scope);
  const sourceMatch=sourceMatches[0];
  assert.ok(sourceMatch,"Schema for "+scope+" must be readable");
  const permitted=[...sourceMatch[1].matchAll(/"([a-z][a-z0-9_]*)"/g)]
    .map(match=>match[1]);
  if(scope==="asset"){
    assert.ok(sourceMatch[1].includes("*_ASSET_RUNTIME_PREFERENCES"));
    const preferences=configurationSource.match(/^_ASSET_RUNTIME_PREFERENCES = \(([\s\S]*?)^\)/m);
    assert.ok(preferences,"Shared Asset runtime preference fields must be readable");
    permitted.push(...[...preferences[1].matchAll(/"([a-z][a-z0-9_]*)"/g)].map(match=>match[1]));
  }
  const start=groupSource.indexOf("  "+scope+": [");
  const after=index+1<scopeList.length?
    groupSource.indexOf("  "+scopeList[index+1]+": [",start):
    groupSource.indexOf("\n};",start);
  assert.ok(start>=0&&after>start,"Owner field groups for "+scope);
  const uiFields=new Set([...groupSource.slice(start,after)
    .matchAll(/"([a-z][a-z0-9_]*)"/g)].map(match=>match[1]));
  // Legacy commissioning is a derived compatibility projection, not a UX setting.
  const missing=[...new Set(permitted)].filter(field=>!uiFields.has(field) &&
    !(scope==="charger"&&["physical_commissioned","dedicated_asset_id"].includes(field)));
  assert.deepEqual(missing,[],"No "+scope+
    " configuration field may silently disappear from its logical UX object");
}

class Element {
  constructor(tag){this.tag=tag;this.tagName=String(tag||"").toUpperCase();this.children=[];this.attributes={};this.events={};this.style={};this.textContent="";this.value="";}
  append(...items){this.children.push(...items);}
  replaceChildren(...items){this.children=[...items];}
  setAttribute(k,v){this.attributes[k]=v;}
  getAttribute(k){return this.attributes[k]??null;}
  addEventListener(k,handler){
    const previous=this.events[k];
    this.events[k]=previous?(...args)=>{previous(...args);handler(...args);}:handler;
  }
  attachShadow(){this.shadowRoot=new Element("shadow");return this.shadowRoot;}
  click(){if(this.events.click)this.events.click();}
}
const registry=new Map();
global.HTMLElement=Element;
global.customElements={get:(n)=>registry.get(n),define:(n,c)=>registry.set(n,c)};
global.window={};
Object.defineProperty(globalThis,"crypto",{value:require("node:crypto").webcrypto,configurable:true});
global.document={
  createElement:(tag)=>registry.has(tag)?new (registry.get(tag))():new Element(tag),
  createElementNS:(_ns,tag)=>new Element(tag),
  createTextNode:(text)=>{const n=new Element("#text");n.textContent=text;return n;}
};
require("node:vm").runInThisContext(uiSource,{filename:"robotix-multicharge.js"});
const Card=customElements.get("robotix-multicharge-card");
assert.ok(Card,"native custom card registered");
const costDisplay=new Card();
assert.ok(costDisplay.formatCost({cost:-1.25,currency:"EUR",basis:"spot"}).includes("-"),"Negative reference prices remain negative");
assert.ok(costDisplay.formatCost({cost:null,covered_cost:0.75,currency:"EUR",basis:"variable_reference"}).includes("Partial coverage"),"Partial amount stays qualified");
assert.ok(costDisplay.formatCost({cost:null,currency:"EUR"}).includes("Unknown"),"Missing cost is not zero");
const economicBox=new Element("div");
costDisplay.planEconomicLine(economicBox,{estimated_cost:0.225,currency:"EUR",price_basis:"effective",
  baseline_comparable:true,estimated_saving:0.05,planned_runs:2,all_goals_covered:true});
const economicsText=economicBox.children[0].children.map(x=>x.textContent).join(" ");
assert.ok(economicsText.includes("Modeled plan")&&economicsText.includes("Difference vs initial plan"));
assert.ok(economicsText.includes("Not a bill or measured saving"));
const unknownEconomic=new Element("div");
costDisplay.planEconomicLine(unknownEconomic,{estimated_cost:null,baseline_comparable:false,planned_runs:1});
assert.ok(unknownEconomic.children[0].children[0].textContent.includes("Cost valuation unavailable"));
assert.ok(!unknownEconomic.children[0].children[1].textContent.includes("Difference vs initial plan"));
const lifecycleBox=new Element("div");
costDisplay.financePeriodRow(lifecycleBox,"Site total",{days_expected:3,days_available:1,
  monitoring_lifecycle:{missing_days_before_entry_creation:1,missing_days_since_entry_creation:1}});
assert.ok(lifecycleBox.children[0].children.some(x=>x.textContent.includes("Missing days before entry creation 1")
  &&x.textContent.includes("Missing days since entry creation 1")));
// The same selected backend bins feed cost and energy, without converting
// unknown/partial/mixed or negative values to a fabricated complete bill.
const financeGraph=new Element("div");
costDisplay._data={timezone:"Europe/Brussels",configuration:{assets:[{id:"a",name:"Car",plan_color:"blue"}]},plan_palette:{blue:"#0077bb"}};
const chartRow=(hour,energy,cost,currency="EUR",basis="variable_reference",partial=false)=>({
  start:"2026-11-30T"+hour+":00:00+01:00",
  end:"2026-11-30T"+String(Number(hour)+1).padStart(2,"0")+":00:00+01:00",
  observed_seconds:energy===null?0:3600,observed_energy_kwh:energy??0,
  cost:partial?null:cost,covered_cost:cost,currency,basis,quality:partial?"partial_coverage":"qualified_reference_estimate"
});
const chartRows={"01":chartRow("01",1,-0.25),"02":chartRow("02",null,null),"03":chartRow("03",2,0.5,"USD","spot",true)};
const chartRange={finance_slices:[{key:"today"}],finance_hourly:{matches_period:false,
  finance_slices:Object.keys(chartRows).map(key=>({key})),
  period_costs:{controller:{site:chartRows},asset:{a:chartRows}},period_reconciliation:{}}};
costDisplay.financeChart(financeGraph,chartRange,{group:"asset",owner:"a"});
const financePlots=[];visit(financeGraph,n=>{if(n._mcSignature)financePlots.push(JSON.parse(n._mcSignature));});
assert.equal(financePlots.length,3,"Separate currency axes and consumption chart");
assert.deepEqual(financePlots[0].series[0].data.map(x=>x.y),[-0.25,null,null]);
assert.deepEqual(financePlots[1].series[0].data.map(x=>x.y),[null,null,0.5]);
assert.equal(financePlots[1].series[0].data[2].qualification,"Partial coverage");
assert.deepEqual(financePlots[2].series[0].data.map(x=>x.y),[1,null,2]);
assert.ok(content(financeGraph).includes("Hourly coverage differs"));
const duplicateGraph=new Element("div");
costDisplay._data.configuration.assets.push({id:"b",name:"Car",plan_color:"blue"});
const partialEnergy={...chartRows["01"],expected_seconds:7200};
const duplicateRange={finance_slices:[{key:"01"}],period_costs:{
  controller:{site:{"01":partialEnergy}},asset:{a:{"01":partialEnergy},b:{"01":{...partialEnergy,expected_seconds:3600}}}
},period_reconciliation:{}};
costDisplay.financeChart(duplicateGraph,duplicateRange,{group:"asset",owner:""});
const duplicatePlots=[];visit(duplicateGraph,n=>{if(n._mcSignature)duplicatePlots.push(JSON.parse(n._mcSignature));});
assert.equal(duplicatePlots.length,2);
assert.deepEqual(duplicatePlots[1].series.map(s=>s.name),["Car (a)","Car (b)"],"Equal display names must not merge distinct chart series");
assert.equal(duplicatePlots[1].series[0].data[0].qualification,"Partial coverage");
assert.equal(duplicatePlots[1].series[1].data[0].qualification,"");
const liveProgress=new Element("div");
costDisplay._data.active_sessions={drive:{asset_id:"a",started_at:"2026-11-30T01:00:00+01:00",actual_energy_kwh:0.5,elapsed_minutes:10,requested_kwh:2}};
costDisplay.activeSessionDetails(liveProgress,{id:"drive"},"a");
assert.equal(liveProgress.children[0].children[0].getAttribute("data-active-session"),"drive");
assert.ok(content(liveProgress).includes("Active session")&&content(liveProgress).includes("0.50 kWh"));
assert.ok(!find(liveProgress,"details"),"Operational session progress is not behind a disclosure");
costDisplay._data.active_sessions.drive.actual_energy_kwh=1.25;
for(const update of costDisplay._liveUpdates)update();
assert.ok(content(liveProgress).includes("1.25 kWh"),"Progress refreshes without rebuilding the owner card");
costDisplay._data.active_sessions.drive.asset_id="other";
for(const update of costDisplay._liveUpdates)update();
assert.equal(liveProgress.children[0].children.length,0,"Other asset's session must not remain visible");
costDisplay._data.active_sessions.drive.asset_id="a";
for(const update of costDisplay._liveUpdates)update();
assert.ok(content(liveProgress).includes("1.25 kWh"),"A fresh matching session returns");
costDisplay._data.active_sessions={};
for(const update of costDisplay._liveUpdates)update();
assert.equal(liveProgress.children[0].children.length,0,"Closed session clears progress without a full render");
const Panel=customElements.get("robotix-multicharge-panel");
assert.ok(Panel,"native HA sidebar panel element registered");
const version=JSON.parse(fs.readFileSync(path.join(__dirname,"../custom_components/robotix_multicharge/manifest.json"),"utf8")).version;
const suffix="-v"+version.replace(/\./g,"-");
const VersionedPanel=customElements.get("robotix-multicharge-panel"+suffix);
const VersionedCard=customElements.get("robotix-multicharge-card"+suffix);
assert.ok(VersionedPanel&&VersionedCard,"release-specific native element registration");
const nativePanel=new VersionedPanel();
assert.ok(nativePanel._card instanceof Card && nativePanel._card instanceof VersionedCard,
  "sidebar reuses the exact released five-view native card");
// A previous stable alias must not prevent the new release-specific panel/card.
const vm=require("node:vm"), previousRegistry=new Map();
class PriorCard extends Element {}
class PriorPanel extends Element {}
previousRegistry.set("robotix-multicharge-card",PriorCard);
previousRegistry.set("robotix-multicharge-panel",PriorPanel);
const previousDocument={...global.document,createElement:tag=>previousRegistry.has(tag)?new (previousRegistry.get(tag))():new Element(tag)};
const previousContext={HTMLElement:Element,customElements:{get:n=>previousRegistry.get(n),define:(n,c)=>previousRegistry.set(n,c)},window:{},document:previousDocument};
vm.runInNewContext(uiSource,previousContext);
vm.runInNewContext(uiSource,previousContext); // duplicate load must not redeclare globals or override elements
const freshPanel=new (previousRegistry.get("robotix-multicharge-panel"+suffix))();
assert.equal(previousRegistry.get("robotix-multicharge-card"),PriorCard);
assert.equal(previousRegistry.get("robotix-multicharge-panel"),PriorPanel);
assert.ok(freshPanel._card instanceof previousRegistry.get("robotix-multicharge-card"+suffix));
assert.ok(!(freshPanel._card instanceof PriorCard),"native sidebar must not instantiate predecessor card");
assert.ok(nativePanel.shadowRoot.children.includes(nativePanel._content),
  "sidebar has standalone rendered content");
assert.equal(nativePanel._content.children[0],nativePanel._menu,"Native HA navigation precedes the card");
assert.equal(nativePanel._menu.hidden,true,"No navigation before HA host state is known");
const menuEvents=[];
nativePanel._menu.dispatchEvent=event=>{menuEvents.push(event);return true;};
const menuHass={user:{id:"resident",is_admin:false},localize:key=>key==="ui.sidebar.sidebar_toggle"?"Open navigatie":""};
let handedToCard;
Object.defineProperty(nativePanel._card,"hass",{set(value){handedToCard=value;}});
nativePanel.narrow=true;
nativePanel.hass=menuHass;
assert.equal(handedToCard,menuHass);
assert.equal(nativePanel._menu.hidden,false);
assert.equal(nativePanel._menu.getAttribute("aria-label"),"Open navigatie");
nativePanel._menu.click();
assert.equal(menuEvents.length,1);
assert.equal(menuEvents[0].type,"hass-toggle-menu");
assert.ok(menuEvents[0].bubbles&&menuEvents[0].composed,"HA event must cross the panel shadow root");
nativePanel.narrow=false;
assert.equal(nativePanel._menu.hidden,true,"No duplicate menu on docked desktop");
nativePanel._menu.click();
assert.equal(menuEvents.length,1,"Hidden control does not dispatch");
nativePanel.hass={...menuHass,dockedSidebar:"always_hidden"};
assert.equal(nativePanel._menu.hidden,false,"Desktop with hidden HA sidebar keeps access");
nativePanel.narrow=true;
nativePanel.hass={...menuHass,kioskMode:true};
assert.equal(nativePanel._menu.hidden,true,"Respect native kiosk mode");
nativePanel.hass={...menuHass,auth:{external:{config:{hasSidebar:true}}}};
assert.equal(nativePanel._menu.hidden,true,"External host owns sidebar");
nativePanel.hass=menuHass;
assert.equal(nativePanel._menu.hidden,false);
assert.ok(!freshPanel._card._menu,"Embedded card has no duplicate HA menu");


assert.equal(window.customCards.filter(c=>c.type==="robotix-multicharge-card").length,1);
function saveNativeDraft(card,input,calls){
  const before=calls.length;
  input.events.change();
  assert.equal(calls.length,before,"Changing configuration choice must not write before Save");
  let actions;
  visit(card.shadowRoot,node=>{
    if((node.attributes["data-native-edit-for"]||"").split(" ").includes(input.attributes.id))actions=node;
  });
  assert.ok(actions,"Native owner has contextual Save/Cancel");
  const save=find(actions,"button","Save");
  assert.ok(save&&!save.disabled);
  save.click();
}
const fixture={
  controller_id:"site",timezone:"Europe/Brussels",start:"2026-11-22T00:00:00+01:00",
  end:"2026-11-23T00:00:00+01:00",status:"proposed",
  configuration:{
    controller:{id:"site",name:"Sample",mode:"Ready By",max_parallel:2,max_power_kw:7},
    assets:[{id:"car",name:"Family car",kind:"car",plan_color:"pink",target_soc:80,
             ready_by:"2026-11-22T18:00:00+01:00"}],
    chargers:[{id:"drive",name:"Driveway",plan_color:"green",kind:"on_off",rated_power_kw:3.6,
               asset:"car",phase_count:1}]
  },
  live:{active_chargers:1,connected_chargers:1,charging_chargers:1,actual_power_kw:2.3},
  plan_palette:{pink:"#B05D81",green:"#32816E",blue:"#3779B9"},
  asset_selection_options:{none:null,"Family car":"car"},
  preference_entities:{
    controller:{name:"text.site_name",mode:"select.site_mode",
                max_parallel:"number.site_parallel",max_power_kw:"number.site_kw",
                plan_label_mode:"select.site_labels",
                plan_color_by:"select.site_colors",
                show_indicative_forecast:"select.site_forecast"},
    assets:{car:{plan_color:"select.car_color",target_soc:"number.car_target",
                 ready_by:"datetime.car_ready_by",ready_by_repeat:"select.car_repeat",
                 priority:"number.car_priority"}},
    chargers:{drive:{plan_color:"select.drive_color",asset:"select.drive_vehicle",start:"button.registered_drive_start",manual_stop:"button.registered_drive_stop",auto:"button.registered_drive_auto"}}
  },
  observations:{
    assets:{car:{soc:{quality:"ok",value:20,reason:"OK"}}},
    chargers:{drive:{connected:{quality:"ok",value:true,reason:"OK"},
                     power_kw:{quality:"ok",value:2.3,reason:"OK"}}},
    sources:{tariff_quality:"SOURCE_NOT_SELECTED"}
  },
  slots:[{charger_id:"drive",asset_id:"car",start:"2026-11-22T12:00:00+01:00",
          end:"2026-11-22T12:15:00+01:00",proposed_power_kw:3.6,
          actual_power_kw:null,accepted_power_kw:null}],
  reasons:{drive:"PROPOSED"},shortfall_kwh:{drive:0}
};
function visit(node,visitor){
  visitor(node);
  for(const child of node.children||[])visit(child,visitor);
}
function find(node,tag,label){
  let found;
  visit(node,x=>{
    if(!found&&x.tag===tag&&(label===undefined||x.textContent===label))found=x;
  });
  return found;
}
// The same card shows real partial measurements without calling the
// covered financial energy a full session total.
{
  const card=new Card();card._data={timezone:"UTC"};
  const root=document.createElement("div");
  card.sessionMetrics(root,{elapsed_minutes:30,actual_energy_kwh:null,
    observed_draw_minutes:10,draw_duration_quality:"partial_power_history",
    observed_portion:{energy_kwh:0.333333,duration_minutes:15,average_power_kw:1.333333,
      peak_power_kw:2,power_duration_minutes:15}},false,true);
  const displayed=content(root);
  for(const value of ["0.33 kWh","1.33 kW","2.00 kW","15.0 min","Partial coverage","Elapsed time","Observed draw time","10.0 min"])
    assert.ok(displayed.includes(value),value);
  const full=document.createElement("div");
  card.sessionMetrics(full,{elapsed_minutes:30,actual_energy_kwh:0.8,average_power_kw:1.6,
    observed_portion:{energy_kwh:0.33,duration_minutes:15,average_power_kw:1.33,
      peak_power_kw:2,power_duration_minutes:15}},false,true);
  assert.ok(content(full).includes("0.80 kWh")&&content(full).includes("1.60 kW"));
  assert.ok(!content(full).includes("0.33 kWh"));
  const zero=document.createElement("div");
  card.sessionMetrics(zero,{elapsed_minutes:13,actual_energy_kwh:0,energy_quality:"measured"},false,true);
  assert.ok(content(zero).includes("0.00 kWh"));
  const split=document.createElement("div");
  card.sessionMetrics(split,{actual_energy_kwh:0.144,observed_energy_kwh:0.156618,
    financial:{session_energy_kwh:0.144,session_energy_quality:"measured_receipt",
      priced_energy_kwh:0.156618,energy_comparison:"different_energy_basis"}},false,true);
  assert.ok(content(split).includes("0.144 kWh")&&!content(split).includes("0.157 kWh"));
  const invalid=document.createElement("div");
  card.sessionMetrics(invalid,{actual_energy_kwh:5,energy_quality:"unknown",
    financial:{session_energy_kwh:null,session_energy_quality:"unknown",priced_energy_kwh:null}},false,true);
  assert.ok(content(invalid).includes("Unknown")&&!content(invalid).includes("5.00 kWh"));
  const external=document.createElement("div");
  card.sessionMetrics(external,{observed_energy_kwh:0.3,observed_duration_minutes:10,
    complete_observed_window:false,financial:{session_energy_kwh:null,
      session_energy_quality:"partial_observation",priced_energy_kwh:0.3}},true,true);
  assert.ok(content(external).includes("0.30 kWh")&&content(external).includes("Partial coverage"));
  const missing=document.createElement("div");
  card.sessionMetrics(missing,{elapsed_minutes:30,estimated_covered_energy_kwh:0.3},false,true);
  assert.ok(content(missing).includes("Unknown")&&!content(missing).includes("0.30 kWh"));
}
function ownerDraft(root,key){
  let result;visit(root,node=>{if(node.attributes["data-owner-editor"]===key)result=node;});return result;
}
function ownerDraftField(root,key){
  let result;visit(root,node=>{if(node.attributes["data-owner-field"]===key)result=node;});return result;
}
function content(node){
  let text="";visit(node,x=>{if(x.textContent)text+=x.textContent+"\n";});return text;
}
async function main(){
  // Pending UI readback is not a cross-charger lock. STOP can preempt
  // its own START too; duplicate STOP and late START feedback are guarded.
  const permissionsCard=new Card();
  permissionsCard._hass={user:{id:"resident",is_admin:false}};
  permissionsCard._dataActor="resident";
  permissionsCard._data={resident_controls:{chargers:{a:["start","manual_stop","auto","pause","resume","stop"]}}};
  for(const action of ["manual_start","manual_adjust","manual_stop","auto","pause","resume"])
    assert.equal(permissionsCard.canCharge("a",action),true);
  assert.equal(permissionsCard.canCharge("a","stop"),false,"Protective STOP remains administrator-only");
  assert.equal(permissionsCard.canCharge("a","unknown"),false);
  assert.equal(permissionsCard.canCharge("b","manual_start"),false);

  const concurrent=new Card(), pendingCommands=[];
  concurrent.render=()=>{};concurrent.load=async()=>{};
  concurrent._data={controller_id:"site",configuration_revision:"concurrent-revision",preference_entities:{chargers:{a:{start:"button.registered_a_start",manual_stop:"button.registered_a_stop"},b:{manual_stop:"button.registered_b_stop"}}}};
  concurrent._hass={user:{is_admin:true},
    callWS:req=>new Promise(resolve=>pendingCommands.push({req,resolve})),
    callService:(domain,service,args)=>new Promise(resolve=>pendingCommands.push({req:{domain,service,...args},resolve}))};
  const starting=concurrent.command("a","manual_start",{duration_minutes:30});
  const otherStop=concurrent.command("b","manual_stop");
  const ownStop=concurrent.command("a","manual_stop");
  await concurrent.command("a","manual_stop");
  await concurrent.command("a","manual_start",{duration_minutes:30});
  assert.deepEqual(pendingCommands.map(x=>x.req.entity_id||x.req.target?.entity_id),["button.registered_a_start","button.registered_b_stop","button.registered_a_stop"]);
  assert.equal(pendingCommands[0].req.type,"call_service");
  assert.equal(pendingCommands[0].req.service,"charging_action");
  assert.equal(pendingCommands[0].req.service_data.expected_revision,"concurrent-revision");
  assert.deepEqual(pendingCommands[2].req,{domain:"button",service:"press",entity_id:"button.registered_a_stop"});
  concurrent._data.command_outcomes={a:{charger_id:"a",controller_id:"site",configuration_revision:"concurrent-revision",ha_context_id:"ctx-a-stop",status:"confirmed",reason:"STOP_CONFIRMED"}};
  pendingCommands[2].resolve({context:{id:"ctx-a-stop"}});await ownStop;
  assert.equal(concurrent._commandFeedback.a.reason,"STOP_CONFIRMED");
  pendingCommands[0].resolve({context:{id:"ctx-start"},response:{charger_id:"a",controller_id:"site",configuration_revision:"concurrent-revision",ha_context_id:"ctx-start",status:"rejected",reason:"START_PREEMPTED"}});await starting;
  assert.equal(concurrent._commandFeedback.a.reason,"STOP_CONFIRMED","late START must not overwrite newer STOP");
  pendingCommands[1].resolve({context:{id:"ctx-b-stop"}});await otherStop;
  assert.equal(concurrent._commandFeedback.b.status,"accepted_unconfirmed","Service acknowledgement without exact receipt is not physical proof");
  concurrent.reconcileNativeCommandFeedback({command_outcomes:{b:{charger_id:"b",ha_context_id:"wrong-context",status:"confirmed"}}});
  assert.equal(concurrent._commandFeedback.b.status,"accepted_unconfirmed","An unrelated native receipt cannot confirm this command");
  const bReceipt={charger_id:"b",controller_id:"site",configuration_revision:"concurrent-revision",
    ha_context_id:"ctx-b-stop",status:"confirmed",reason:"STOP_CONFIRMED"};
  concurrent.reconcileNativeCommandFeedback({command_outcomes:{b:{charger_id:"b",ha_context_id:"ctx-b-stop",status:"confirmed",reason:"STOP_CONFIRMED"}}});
  assert.equal(concurrent._commandFeedback.b.status,"accepted_unconfirmed","Missing scope is not exact readback");
  concurrent.reconcileNativeCommandFeedback({controller_id:"foreign",configuration_revision:"concurrent-revision",
    command_outcomes:{b:{...bReceipt,controller_id:"foreign"}}});
  assert.equal(concurrent._commandFeedback.b.status,"accepted_unconfirmed","Different Controller cannot confirm");
  concurrent.reconcileNativeCommandFeedback({controller_id:"site",configuration_revision:"new-revision",
    command_outcomes:{b:{...bReceipt,configuration_revision:"new-revision"}}});
  assert.equal(concurrent._commandFeedback.b.status,"accepted_unconfirmed","New revision cannot confirm old request");
  concurrent.reconcileNativeCommandFeedback({controller_id:"site",configuration_revision:"concurrent-revision",
    command_outcomes:{b:{...bReceipt,configuration_revision:"new-revision"}}});
  assert.equal(concurrent._commandFeedback.b.status,"accepted_unconfirmed","Receipt revision must match current snapshot");
  concurrent.reconcileNativeCommandFeedback({controller_id:"site",configuration_revision:"concurrent-revision",
    command_outcomes:{b:bReceipt}});
  assert.equal(concurrent._commandFeedback.b.reason,"STOP_CONFIRMED");
  assert.deepEqual(concurrent._commandPending,{});
  // Later authoritative STOP recovery must retire an unresolved local alert,
  // but neither an unchanged receipt nor another configuration may do so.
  concurrent._commandFeedback.a={status:"execution_unknown",reason:"COMMAND_REQUEST_FAILED"};
  const recoveryData={controller_id:"site",configuration_revision:"concurrent-revision",
    command_capabilities:{a:{recovery_required:true}},
    command_outcomes:{a:{charger_id:"a",controller_id:"site",configuration_revision:"concurrent-revision",request_id:"lost",action:"stop",status:"execution_unknown"}}};
  concurrent.reconcileNativeCommandFeedback(recoveryData);
  recoveryData.command_capabilities.a.recovery_required=false;
  recoveryData.command_outcomes.a.status="confirmed";
  concurrent.reconcileNativeCommandFeedback(recoveryData);
  assert.equal(concurrent._commandFeedback.a.status,"execution_unknown");
  recoveryData.command_outcomes.a.request_id="new-stop";
  recoveryData.configuration_revision="different-revision";
  concurrent.reconcileNativeCommandFeedback(recoveryData);
  assert.equal(concurrent._commandFeedback.a.status,"execution_unknown");
  recoveryData.configuration_revision="concurrent-revision";
  concurrent.reconcileNativeCommandFeedback(recoveryData);
  assert.equal(concurrent._commandFeedback.a,undefined,"New exact-owner recovery STOP supersedes stale local alert");

  // A slow Recorder request must not hold live controls, command readback
  // or configuration refresh behind history. Reject obsolete enrichments.
  const slowHistoryCard=new Card();
  let liveRevision=1, historyResolve, historyCalls=0;
  const snapshot=()=>({...JSON.parse(JSON.stringify(fixture)),
    configuration_revision:"history-scope",history_revision:liveRevision,
    actual_history_quality:"NOT_REQUESTED",actual_slots:[],observed_sessions:[],
    snapshot_at:new Date().toISOString()});
  slowHistoryCard._hass={user:{is_admin:true},states:{},callWS:async message=>{
    if(message.include_history){
      historyCalls++;
      const old=snapshot();
      return new Promise(resolve=>{historyResolve=()=>resolve({...old,
        actual_history_quality:"MEASURED",actual_slots:[{marker:"old"}]});});
    }
    return snapshot();
  }};
  await slowHistoryCard.load();
  assert.equal(historyCalls,1);
  assert.equal(slowHistoryCard._loading,false,"Live request completed independently of Recorder");
  assert.equal(slowHistoryCard._data.actual_history_quality,"HISTORY_LOADING");
  liveRevision=2;
  await slowHistoryCard.load();
  assert.equal(slowHistoryCard._data.history_revision,2,"New receipt revision delivered while old history is pending");
  let obsoleteRenders=0;
  slowHistoryCard.passiveRender=()=>{obsoleteRenders++;};
  historyResolve();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(obsoleteRenders,0,"Discarded history must not rebuild the current view");
  assert.equal(slowHistoryCard._data.history_revision,2);
  assert.ok(!slowHistoryCard._data.actual_slots.some(x=>x.marker==="old"),"Obsolete history cannot overwrite current snapshot");
  slowHistoryCard.disconnectedCallback();
  // A stale failed read is just as obsolete as a successful response.
  for(const boundary of ["filter","actor","controller","timezone"]){
    const staleCard=new Card();
    let rejectHistory;
    staleCard._hass={user:{id:"original",is_admin:true},states:{},callWS:async message=>{
      if(message.include_history)return new Promise((_resolve,reject)=>{rejectHistory=reject;});
      return snapshot();
    }};
    staleCard._tab="Charging Plan";
    await staleCard.load();
    assert.equal(staleCard._data.actual_history_quality,"HISTORY_LOADING");
    if(boundary==="filter"){staleCard._filter="charger:drive";staleCard._queryScope="charger:drive";}
    if(boundary==="actor"){staleCard._hass.user={id:"new",is_admin:true};staleCard._dataActor="new";}
    if(boundary==="controller")staleCard._data.controller_id="other";
    if(boundary==="timezone")staleCard._data.timezone="UTC";
    rejectHistory(new Error("obsolete"));
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(staleCard._data.actual_history_quality,"HISTORY_LOADING","Old history failure cannot update "+boundary);
    staleCard.disconnectedCallback();
  }
  const actorHistoryCard=new Card();
  let resolveActorHistory;
  actorHistoryCard._hass={user:{id:"first",is_admin:true},states:{},callWS:async message=>{
    if(message.include_history)return new Promise(resolve=>{resolveActorHistory=resolve;});
    return snapshot();
  }};
  await actorHistoryCard.load();
  resolveActorHistory({...snapshot(),actual_history_quality:"MEASURED",actual_slots:[{marker:"first-actor"}]});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(actorHistoryCard._data.actual_history_quality,"MEASURED");
  assert.equal(actorHistoryCard._data.actual_slots[0].marker,"first-actor");
  actorHistoryCard._hass.user={id:"second",is_admin:true};
  await actorHistoryCard.load();
  assert.equal(actorHistoryCard._data.actual_history_quality,"HISTORY_LOADING");
  assert.deepEqual(actorHistoryCard._data.actual_slots,[],"Never reuse previous actor's history");
  resolveActorHistory({...snapshot(),actual_history_quality:"MEASURED",actual_slots:[]});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(actorHistoryCard._data.actual_history_quality,"MEASURED");
  actorHistoryCard.disconnectedCallback();
  // UX-OWNER-01 one canonical object, complete settings and no second store.
  const owners=JSON.parse(JSON.stringify(fixture));
  Object.assign(owners.configuration.controller,{
    solar_source_kind:"grid_export",
    grid_power_direction:"import_positive",
    grid_power_entity:"sensor.site_grid",
    current_price_entity:"sensor.import_eur",
    export_price_entity:"sensor.export_eur",
    solar_power_entity:"sensor.roof_pv",
    home_power_entity:"sensor.house",
    solar_surplus_entity:"sensor.surplus",
    phase_limits_a:{L1:25,L2:32,L3:32},
    plan_label_mode:"both",
    plan_color_by:"vehicle",
    show_indicative_forecast:true,
  });
  Object.assign(owners.configuration.assets[0],{
    soc_stale_entity:"binary_sensor.car_soc_stale",
    vehicle_control_entity:"switch.vehicle_charge",
    vehicle_current_entity:"number.vehicle_current",
    capacity_kwh:72,
    charge_efficiency:0.92,
    max_charge_kw:11,
    minimum_soc_pct:30,
    price_currency:"EUR",
    maximum_price_per_kwh:0.20,
    ready_by_repeat:"specific_days",
    ready_by_weekdays:{mon:"07:00",fri:"18:00"},
    charging_windows:{sun:{start:"22:00",end:"06:00"}},
    expected_connection_at:"2026-11-24T19:00:00+01:00",
    opportunistic_kind:"type1",
  });
  Object.assign(owners.configuration.chargers[0],{
    control_owner:"external",physical_commissioned:false,
    control_entity:"switch.charger",
    connected_entity:"binary_sensor.plug",
    power_entity:"sensor.charge_power",
    energy_entity:"sensor.charge_energy",
    session_entity:"sensor.session",
    min_current_a:6,max_current_a:32,current_step_a:1,
    fixed_current_a:16,phase_ids:["L1"],phase_count:1,
    voltage_v:230,circuit_id:"garage",circuit_limit_a:32,
  });
  owners.completed_sessions=[{
    charger_id:"drive",asset_id:"historical_guest",
    started_at:"2026-11-21T20:00:00+01:00",
    ended_at:"2026-11-21T21:00:00+01:00",
    actual_energy_kwh:3.5,cost:null,
    stop_reason:"USER_STOP",physical_stop_confirmed:true,
  }];
  owners.preference_entities.controller.solar_source_kind="select.site_solar_kind";
  owners.preference_entities.controller.grid_power_direction="select.site_meter_sign";
  owners.preference_entities.controller.grid_power_entity="text.site_grid";
  owners.preference_entities.controller.current_price_entity="text.site_import";
  const siteCommands=[];
  const site=new Card();site.setConfig({});
  owners.configuration_revision="site-before";
  site.hass={user:{is_admin:true},language:"en",states:{},
    callWS:async request=>{
      if(request.type==="robotix_multicharge/update_settings"){
        siteCommands.push(request);Object.assign(owners.configuration.controller,request.changes);
        owners.configuration_revision="site-confirmed";
        return {status:"accepted_unconfirmed",expected_revision:"site-confirmed"};
      }
      return owners;
    },
    callService:async(domain,action,args)=>{
      siteCommands.push({domain,action,args});
    }};
  await new Promise(resolve=>setImmediate(resolve));
  site._tab="Overview";site.render();
  const icon=find(site.shadowRoot,"ha-icon");
  assert.ok(icon&&icon.attributes.icon.startsWith("mdi:"),"Native visual icons must render");
  let battery;visit(site.shadowRoot,x=>{if(x.attributes?.role==="progressbar")battery=x;});
  assert.equal(battery?.attributes["aria-valuenow"],"20","Qualified battery is rendered");
  owners.observations.assets.car.soc={quality:"stale",value:20};
  site.render();battery=undefined;visit(site.shadowRoot,x=>{if(x.attributes?.role==="progressbar")battery=x;});
  assert.equal(battery,undefined,"Do not render an unqualified battery level");
  owners.observations.assets.car.soc={quality:"ok",value:20,reason:"OK"};
  site._tab="Settings";site._settingsOpen="Charging site";site.render();
  const siteText=content(site.shadowRoot);
  for(const label of ["Complete object settings & sources",
                      "Maximum per-phase current","Solar production sensor",
                      "Current import price source","Grid sensor sign",
                      "Show unreserved forecast"]){
    assert.ok(siteText.includes(label),"Site owner must expose "+label);
  }
  const siteEditor=ownerDraft(site.shadowRoot,"controller:site");
  const phases=ownerDraftField(siteEditor,"controller:site:phase_limits_a");
  assert.equal(find(phases,"input").value,"25","Verified phase limit remains editable");
  const gridField=ownerDraftField(siteEditor,"controller:site:grid_power_entity");
  assert.equal(find(gridField,"select").value,"sensor.site_grid");
  assert.ok(!find(gridField,"input"),"Source field never accepts an arbitrary entity ID");
  const nativeRef=(root,id)=>{let hit;visit(root,node=>{if(node.attributes["data-entity-reference"]===id)hit=node;});return hit;};
  const inspect=(node,id)=>{
    assert.ok(node,"Exact native reference must be clickable");
    assert.equal(node.textContent,id);
    let event;node.dispatchEvent=emitted=>{event=emitted;return true;};
    node.click();
    assert.equal(event.type,"hass-more-info");
    assert.deepEqual(event.detail,{entityId:id});
    assert.equal(event.bubbles,true);assert.equal(event.composed,true);
  };
  if(typeof global.CustomEvent==="undefined")global.CustomEvent=class extends Event{
    constructor(type,options){super(type,options);this.detail=options.detail;}
  };
  inspect(nativeRef(gridField,"sensor.site_grid"),"sensor.site_grid");
  assert.equal(siteCommands.length,0,"More info is read-only in MultiCharge");
  assert.equal(site._unsavedInput,false);
  const sourceChoice=find(gridField,"select");
  sourceChoice.value="";sourceChoice.events.change();
  assert.ok(!nativeRef(gridField,"sensor.site_grid"),"No selected entity, no inspection link");
  assert.equal(site._unsavedInput,true,"Source change must retain existing dirty tracking");
  sourceChoice.value="sensor.site_grid";sourceChoice.events.change();
  inspect(nativeRef(gridField,"sensor.site_grid"),"sensor.site_grid");
  const readOnly=new Card();readOnly.setConfig({});
  readOnly._hass={user:{is_admin:false},language:"en",states:{}};
  readOnly._data=owners;readOnly._tab="Settings";readOnly.render();
  inspect(nativeRef(readOnly.shadowRoot,"sensor.site_grid"),"sensor.site_grid");
  assert.equal(siteCommands.length,0);
  const sourceType=find(ownerDraftField(siteEditor,"controller:site:solar_source_kind"),"select");
  const meterSign=find(ownerDraftField(siteEditor,"controller:site:grid_power_direction"),"select");
  assert.ok(sourceType&&meterSign);
  sourceType.value="direct_surplus";sourceType.events.change();
  meterSign.value="export_positive";meterSign.events.change();
  assert.equal(siteCommands.length,0,"Controller fields are drafts");
  find(siteEditor,"button","Save").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(siteCommands.length,1,"One guarded Controller Save");
  assert.deepEqual(siteCommands[0].changes,{solar_source_kind:"direct_surplus",grid_power_direction:"export_positive"});
  assert.equal(siteCommands[0].expected_revision,"site-before");
  assert.equal(site._settingsFeedback.status,"confirmed");

  const vehicle=new Card();vehicle.setConfig({});
  vehicle.hass={user:{is_admin:true},language:"en",states:{},
    callWS:async()=>owners};
  await new Promise(resolve=>setImmediate(resolve));
  vehicle._tab="Chargeable Assets";vehicle.render();
  find(vehicle.shadowRoot,"summary","Asset settings").click();
  const vehicleText=content(vehicle.shadowRoot);
  for(const label of ["Vehicle identity & lifetime","Goal & timing",
                      "Price & charging decisions","Battery & source references",
                      "Battery freshness sensor","Vehicle-native current setting",
                      "Allowed charging time windows","Opportunistic strategy"]){
    assert.ok(vehicleText.includes(label),"Vehicle object must expose "+label);
  }
  // Object-first Basic keeps novice actions visible; Expert grouped properties
  // are native keyboard-accessible folds, not an intimidating long form.
  const vehicleFolds=[];
  visit(vehicle.shadowRoot,node=>{
    if(node.tag==="details"&&node.attributes["data-owner-group"])
      vehicleFolds.push(node);
  });
  assert.ok(vehicleFolds.some(row=>row.open)&&vehicleFolds.some(row=>!row.open),
    "Identity is accessible while specialist fields remain grouped");
  assert.ok(vehicleFolds.every(row=>
    row.children[0]?.tag==="summary"&&row.children[1]?.className==="owner-fields"),
    "Native summary/fields semantics support keyboard and dense layout");
  assert.ok(find(vehicle.shadowRoot,"button","Set charging goal"),
    "Novice Goal is not hidden in a technical fold");
  const vehicleEditor=ownerDraft(vehicle.shadowRoot,"asset:car");
  assert.ok(vehicleEditor);
  for(const field of ["ready_by","expires_at","earliest_start_at","expected_connection_at"]){
    const input=find(ownerDraftField(vehicleEditor,"asset:car:"+field),"input");
    assert.equal(input.attributes.type,"datetime-local",field+" uses native date/time input");
  }
  const guest=find(ownerDraftField(vehicleEditor,"asset:car:temporary"),"select");
  assert.ok(guest.children.some(option=>option.value==="false"&&option.textContent==="No"));
  const direct=new Element("div");
  const stored="2026-10-25T02:30:00+01:00";
  const readDate=vehicle.dashboardFieldControl(direct,"asset",{id:"car",expires_at:stored},"expires_at");
  assert.equal(readDate(),stored,"Unchanged ambiguous wall-clock date retains original offset");
  const dateInput=find(direct,"input");dateInput.value="2026-12-03T08:30";
  assert.equal(readDate(),"2026-12-03T08:30","Edited date goes through native site-local admission");
  const missing=new Element("div");
  const readSource=vehicle.dashboardFieldControl(missing,"asset",{id:"car",soc_entity:"sensor.absent"},"soc_entity");
  assert.equal(readSource(),"sensor.absent","Unavailable bound entity remains selected");
  assert.ok(content(missing).includes("Unavailable"));
  const statusList=new Element("div");
  const readStatuses=vehicle.dashboardFieldControl(statusList,"charger",{id:"drive",connected_states:["Preparing","Charging"]},"connected_states");
  assert.deepEqual(readStatuses(),["Preparing","Charging"],"Structured status list preserves exact values");
  find(statusList,"button","Remove").click();
  assert.deepEqual(readStatuses(),["Charging"]);
  assert.equal(find(ownerDraftField(vehicleEditor,"asset:car:soc_stale_entity"),"select").value,"binary_sensor.car_soc_stale");
  const weekday=ownerDraftField(vehicleEditor,"asset:car:ready_by_weekdays");
  let fridayTime;visit(weekday,node=>{if(node.tag==="input"&&node.attributes.id?.startsWith("multicharge-fri-"))fridayTime=node;});
  assert.equal(fridayTime.value,"18:00","Per-day Ready By remains under owning Vehicle");

  const evse=new Card();evse.setConfig({});
  evse.hass={user:{is_admin:true},language:"en",states:{},
    callWS:async request=>request.history_date?{...owners,start:request.history_date+"T00:00:00+01:00",end:request.history_date+"T23:59:59+01:00",snapshot_at:request.history_date+"T23:59:59+01:00",actual_history_quality:"SESSION_HISTORY",active_sessions:{},observed_sessions:[]}:owners};
  await new Promise(resolve=>setImmediate(resolve));
  evse._tab="Chargers";evse.render();
  find(evse.shadowRoot,"summary","Charger settings").click();
  const evseText=content(evse.shadowRoot);
  for(const label of ["Physical Charger & verified sources",
                      "Identity & ownership","Connection & meter sources",
                      "Electrical hardware & circuit",
                      "Native Charger control switch","Circuit breaker limit",
                      "Cumulative Charger energy meter",
                      "Energy today","Charging cost today","Last charging session","Activation","Charging session","Charging state"]){
    assert.ok(evseText.includes(label),"Charger owner must expose "+label);
  }
  const financeMetrics=[];
  visit(evse.shadowRoot,node=>{
    if(node.tag==="button"&&node.attributes["data-finance-owner"]==="charger:drive")
      financeMetrics.push(node);
  });
  assert.ok(financeMetrics.some(node=>content(node).includes("Energy today"))&&
    financeMetrics.some(node=>content(node).includes("Charging cost today")),
    "Energy and cost link directly to the owning Charger finance evidence");
  assert.ok(!find(evse.shadowRoot,"button","View finance"),"No redundant finance button");
  const chargerFolds=[];
  visit(evse.shadowRoot,node=>{
    if(node.tag==="details"&&node.attributes["data-owner-group"])
      chargerFolds.push(node);
  });
  assert.ok(chargerFolds.some(row=>row.open)&&chargerFolds.some(row=>!row.open),
    "Charger identity is accessible while specialist fields remain grouped");
  assert.ok(!evseText.includes("historical_guest"),"Operational cards do not duplicate historical receipt detail");
  const chargerEditor=ownerDraft(evse.shadowRoot,"charger:drive");
  assert.ok(chargerEditor);
  assert.equal(find(ownerDraftField(chargerEditor,"charger:drive:energy_entity"),"select").value,"sensor.charge_energy");
  assert.equal(find(ownerDraftField(chargerEditor,"charger:drive:circuit_id"),"input").value,"garage");
  find(evse.shadowRoot,"button","Last charging session").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(evse._tab,"Finance & Consumption");
  assert.equal(evse._financeView.owner,"drive");
  assert.equal(evse._financeView.day,"2026-11-21");
  const historyText=content(evse.shadowRoot);
  assert.ok(historyText.includes("historical_guest"),"Historical identity survives owner deep link");
  assert.ok(historyText.includes("USER_STOP")||historyText.includes("User stop"),"Receipt retains physical STOP reason");
  const ro=new Card();ro.setConfig({});
  ro.hass={user:{is_admin:false},states:{},callWS:async()=>owners};
  await new Promise(resolve=>setImmediate(resolve));
  ro._tab="Chargers";ro.render();
  find(ro.shadowRoot,"summary","Charger settings").click();
  assert.ok(content(ro.shadowRoot).includes("Native Charger control switch"),
    "Read-only user can observe owning technical configuration");
  assert.equal(find(ro.shadowRoot,"a","Configure in Home Assistant"),undefined,
    "Resident cannot acquire a configuration action from technical inventory");

  // UX-OWNER-03 quick-action from Overview must target the *chosen* Vehicle.
  const focused=JSON.parse(JSON.stringify(owners));
  focused.configuration.assets.push({
    id:"visitor",name:"Visitor",kind:"car",temporary:true,
    expires_at:"2026-11-24T22:00:00+01:00",requested_kwh:8.0,
  });
  const focus=new Card();focus.setConfig({});
  focus.hass={user:{is_admin:true},states:{},callWS:async()=>focused};
  await new Promise(resolve=>setImmediate(resolve));
  focus._tab="Overview";focus.render();
  const scheduleButtons=[];
  visit(focus.shadowRoot,node=>{
    if(node.tag==="button"&&node.textContent==="Schedule charging")
      scheduleButtons.push(node);
  });
  assert.equal(scheduleButtons.length,2);
  scheduleButtons[1].click();
  const focusedText=content(focus.shadowRoot);
  assert.equal(focus._tab,"Overview","Schedule editing stays on the selected vehicle card");
  assert.equal(focus._scheduleEditor,"visitor");
  assert.ok(focusedText.includes("When should the vehicle be ready?"));
  assert.ok(focusedText.includes("8 kWh"));
  assert.ok(!focusedText.includes("Vehicle + Charger ID inferred"),
    "Overview never rewrites historical identity from current assignment");

  // UX-ROW-01 novice goals: four goal types are visible on a normal Asset
  // without opening a hidden Settings or Details view. Exactly one atomic
  // Config Entry revision; no physical command or frontend goal database.
  function cardField(root,title){
    let field=null;
    visit(root,node=>{
      if(node.className==="field"&&node.children[0]?.textContent===title)
        field=node.children[1];
    });
    return field;
  }
  for(const [kind,value,field] of [
    ["soc",75,"target_soc"],
    ["energy",8.5,"requested_kwh"],
    ["duration",45,"requested_duration_minutes"],
    ["budget",10,"requested_budget_amount"],
  ]){
    const source=JSON.parse(JSON.stringify(fixture));
    source.configuration_revision="goal-1";
    const writes=[];
    const novice=new Card();
    novice.setConfig({});
    novice.hass={user:{is_admin:true},states:{},
      callWS:async request=>{
        writes.push(request);
        return request.type==="robotix_multicharge/update_settings"?
          {status:"accepted_unconfirmed",expected_revision:"goal-2"}:source;
      }
    };
    await new Promise(resolve=>setImmediate(resolve));
    novice._tab="Chargeable Assets";novice.render();
    const goalButton=find(novice.shadowRoot,"button","Set charging goal");
    assert.ok(goalButton,"A novice must see the primary Goal action on the Asset card");
    assert.equal(find(novice.shadowRoot,"button","Save charging goal"),undefined);
    goalButton.click();
    assert.ok(find(novice.shadowRoot,"button","Schedule charging"),
      "Charging days and times are one explicitly named action away");
    const choice=cardField(novice.shadowRoot,"I want to charge to");
    assert.ok(choice);
    assert.deepEqual(choice.children.map(x=>x.value),
                     ["soc","energy","duration","budget"]);
    choice.value=kind;choice.events.change();
    const amount=cardField(novice.shadowRoot,"Amount");
    assert.ok(amount);
    amount.value=String(value);amount.events.input();
    const goalRevision=novice._data.configuration_revision;
    novice._data.configuration_revision="concurrent-goal";
    find(novice.shadowRoot,"button","Save charging goal").click();
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(writes.filter(x=>x.type==="robotix_multicharge/update_settings").length,0);
    assert.equal(novice._settingsFeedback.status,"rejected");
    assert.equal(cardField(novice.shadowRoot,"Amount").value,String(value));
    novice._data.configuration_revision=goalRevision;
    find(novice.shadowRoot,"button","Save charging goal").click();
    await new Promise(resolve=>setImmediate(resolve));
    const saves=writes.filter(x=>x.type==="robotix_multicharge/update_settings");
    assert.equal(saves.length,1,"one goal produces one transaction");
    assert.equal(saves[0].scope,"asset");
    assert.equal(saves[0].target_id,"car");
    assert.equal(saves[0].changes[field],value);
    for(const other of ["requested_kwh","requested_duration_minutes",
                        "requested_budget_amount"]){
      if(other!==field)assert.equal(saves[0].changes[other],null,
        "exclusive finite goal clears the previous requested type");
    }
    if(kind==="budget")assert.equal(saves[0].changes.requested_budget_currency,"EUR");
    assert.equal(writes.filter(x=>x.type==="robotix_multicharge/command").length,0);
  }
  // UX-ROW-02 the same visible Schedule action opens *both* native
  // weekday/deadline and allowed charging-time controls on the Asset card.
  const scheduleQuick=JSON.parse(JSON.stringify(fixture));
  scheduleQuick.configuration_revision="weekday-a";
  scheduleQuick.preference_entities.assets.car.ready_day_mon="select.mon_ready";
  scheduleQuick.preference_entities.assets.car.charging_window_mon="text.mon_window";
  const quickCard=new Card();
  quickCard.setConfig({});
  quickCard.hass={user:{is_admin:true},states:{},callWS:async()=>scheduleQuick};
  await new Promise(resolve=>setImmediate(resolve));
  quickCard._tab="Chargeable Assets";quickCard.render();
  find(quickCard.shadowRoot,"button","Schedule charging").click();
  assert.ok(content(quickCard.shadowRoot).includes("Charging days"),
    "Ready By weekday selector is shown without Details");
  assert.ok(content(quickCard.shadowRoot).includes("Allowed charging times"),
    "Actual permitted time windows are separately visible");
  assert.ok(find(quickCard.shadowRoot,"button","Hide charging schedule"));
  const readOnlyQuick=new Card();
  readOnlyQuick.setConfig({});
  readOnlyQuick.hass={user:{is_admin:false},states:{},callWS:async()=>scheduleQuick};
  await new Promise(resolve=>setImmediate(resolve));
  readOnlyQuick._tab="Chargeable Assets";readOnlyQuick.render();
  assert.equal(find(readOnlyQuick.shadowRoot,"button","Save charging goal"),undefined,
    "Non-admin only observes true goal and never gains write authority");

  // SCHEDULE-06 owner-native Specific days and time windows.
  const scheduleData=JSON.parse(JSON.stringify(fixture));
  scheduleData.configuration_revision="before-schedule";
  scheduleData.asset_policy_defaults={priority:5,continuous_charging:false,maintain_soc_until_ready_by:false,opportunistic_kind:"off"};
  const asset=scheduleData.configuration.assets[0];
  asset.ready_by_repeat="specific_days";
  asset.ready_by_weekdays={mon:"06:45",wed:"08:30"};
  asset.charging_windows={mon:{start:"22:00",end:"06:00"}};
  const owned=scheduleData.preference_entities.assets.car;
  for(const day of ["mon","tue","wed","thu","fri","sat","sun"]){
    owned["ready_day_"+day]="select.car_day_"+day;
    owned["charging_window_"+day]="text.car_window_"+day;
  }
  owned.continuous_charging="select.car_continuity";
  owned.opportunistic_kind="select.car_opportunity";
  owned.price_currency="text.car_price_currency";
  owned.earliest_start_at="datetime.car_earliest";
  for(const field of ["minimum_soc_pct","maximum_price_per_kwh",
                       "low_price_trigger_per_kwh","low_soc_trigger_pct",
                       "opportunistic_level_pct"])
    owned[field]="number.car_"+field;
  const scheduleCalls=[];
  const scheduleCard=new Card();
  scheduleCard.setConfig({});
  scheduleCard.hass={
    user:{is_admin:true},language:"en",
    states:{
      "select.car_day_mon":{state:"06:45"},
      "select.car_day_wed":{state:"08:30"},
    },
    callWS:async msg=>{
      if(msg.type==="robotix_multicharge/update_settings"){
        scheduleCalls.push(msg);Object.assign(asset,msg.changes);scheduleData.configuration_revision="saved-schedule";
        return {status:"accepted_unconfirmed",expected_revision:"saved-schedule"};
      }
      return scheduleData;
    },
    callService:async(domain,service,args)=>{
      scheduleCalls.push({domain,service,args});
    },
  };
  await new Promise(resolve=>setImmediate(resolve));
  scheduleCard._tab="Chargeable Assets";scheduleCard.render();
  find(scheduleCard.shadowRoot,"summary","Asset settings").click();
  // PARITY-07/08: direct grouped dashboard form writes the canonical
  // Config Entry once, while native HA entities remain separately supported.
  let editor=ownerDraft(scheduleCard.shadowRoot,"asset:car");
  assert.ok(editor);
  const pattern=find(ownerDraftField(editor,"asset:car:continuous_charging"),"select");
  const opportunity=find(ownerDraftField(editor,"asset:car:opportunistic_kind"),"select");
  const color=find(ownerDraftField(editor,"asset:car:plan_color"),"select");
  assert.ok(pattern&&opportunity&&color);
  assert.equal(find(ownerDraftField(editor,"asset:car:priority"),"input").value,"5","Effective runtime default remains visible without a configuration write");
  assert.ok(ownerDraftField(editor,"asset:car:price_currency"));
  assert.ok(ownerDraftField(editor,"asset:car:earliest_start_at"));
  assert.ok(ownerDraftField(editor,"asset:car:minimum_soc_pct"));
  assert.ok(ownerDraftField(editor,"asset:car:maximum_price_per_kwh"));
  pattern.value="true";pattern.events.change();
  opportunity.value="type1";opportunity.events.change();
  color.value="blue";color.events.change();
  assert.equal(scheduleCalls.length,0,"Opening and editing groups must not write");
  const groupedSave=find(editor,"button","Save");
  assert.ok(groupedSave&&!groupedSave.disabled);
  groupedSave.click();
  await new Promise(resolve=>setImmediate(resolve));
  const groupWrites=scheduleCalls.filter(x=>x.type==="robotix_multicharge/update_settings");
  assert.equal(groupWrites.length,1,"One Save across owner groups");
  assert.equal(groupWrites[0].structural,true);
  assert.equal(groupWrites[0].expected_revision,"before-schedule");
  assert.deepEqual(groupWrites[0].changes,{plan_color:"blue",continuous_charging:true,opportunistic_kind:"type1"});
  assert.equal(scheduleCard._settingsFeedback.status,"confirmed");
  assert.equal(asset.plan_color,"blue");
  // The quick schedule journey remains distinct; reset its write counter.
  scheduleCalls.length=0;
  editor=ownerDraft(scheduleCard.shadowRoot,"asset:car");
  const nameDraft=find(ownerDraftField(editor,"asset:car:name"),"input");
  nameDraft.value="Not saved";nameDraft.events.change();
  find(editor,"button","Cancel").click();
  assert.equal(scheduleCalls.length,0);
  assert.equal(find(ownerDraftField(scheduleCard.shadowRoot,"asset:car:name"),"input").value,asset.name);
  find(scheduleCard.shadowRoot,"button","Schedule charging").click();
  assert.ok(content(scheduleCard.shadowRoot).includes("Specific days"),
    "Single Weekly user option replaced by Specific days");
  assert.ok(!content(scheduleCard.shadowRoot).includes("Every week"),
    "Legacy single-weekday recurring option must not appear");
  let monday;
  visit(scheduleCard.shadowRoot,node=>{
    if(node.tag==="input"&&String(node.attributes.id||"").startsWith("multicharge-monday-"))monday=node;
  });
  assert.ok(monday,"Monday has an owned native weekday picker");
  const fieldIds=[];
  visit(scheduleCard.shadowRoot,node=>{
    if(node.attributes?.id)fieldIds.push(node.attributes.id);
  });
  assert.equal(new Set(fieldIds).size,fieldIds.length,
    "All displayed goal/weekday/price inputs must have unique DOM label IDs");
  monday.value="07:00";monday.events.change();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(!scheduleCalls.some(x=>x.type==="robotix_multicharge/update_settings"),"weekday remains a draft before Save");
  const scheduleRevision=scheduleCard._data.configuration_revision;
  scheduleCard._data.configuration_revision="concurrent-schedule";
  find(scheduleCard.shadowRoot,"button","Save schedule").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(scheduleCalls.filter(x=>x.type==="robotix_multicharge/update_settings").length,0);
  assert.equal(scheduleCard._settingsFeedback.status,"rejected");
  scheduleCard._data.configuration_revision=scheduleRevision;
  find(scheduleCard.shadowRoot,"button","Save schedule").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(scheduleCalls.some(x=>x.type==="robotix_multicharge/update_settings"&&x.changes.ready_by_weekdays.mon==="07:00"&&x.changes.ready_by_weekdays.wed==="08:30"),"one atomic schedule Save preserves other weekdays");
  find(scheduleCard.shadowRoot,"button","Schedule charging").click();
  find(scheduleCard.shadowRoot,"button","Allowed charging times").click();
  assert.ok(content(scheduleCard.shadowRoot).includes("Start hour"),
    "Allowed charging hours are distinct from Ready By");
  let startHour;
  visit(scheduleCard.shadowRoot,node=>{
    if(node.tag==="input"&&
      String(node.attributes.id||"").startsWith("multicharge-monday-start-hour-"))startHour=node;
  });
  assert.ok(startHour,"native time input exists for Monday");
  startHour.value="23:00";saveNativeDraft(scheduleCard,startHour,scheduleCalls);
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(scheduleCalls.some(x=>x.domain==="text"&&
    x.args.entity_id==="text.car_window_mon"&&x.args.value==="23:00-06:00"),
    "allowed local charging window updates existing Asset HA Text");

  // Daily -> weekday chips -> individual override, without implicit Save.
  asset.ready_by_repeat="daily";asset.ready_by="2026-11-25T06:00:00+01:00";
  delete asset.ready_by_weekdays;
  scheduleCard._scheduleEditor="car";scheduleCard._windowsOpen="";scheduleCard._calendarDrafts={};scheduleCard.render();
  const priorSaves=scheduleCalls.filter(x=>x.type==="robotix_multicharge/update_settings").length;
  find(scheduleCard.shadowRoot,"button","Specific days").click();
  const dayButton=label=>{
    let result;visit(scheduleCard.shadowRoot,node=>{
      if(node.tag==="button"&&node.attributes["aria-label"]===label)result=node;
    });return result;
  };
  assert.equal(dayButton("Saturday").attributes["aria-pressed"],"true");
  dayButton("Saturday").click();dayButton("Sunday").click();
  find(scheduleCard.shadowRoot,"button","Different times per day").click();
  const friday=cardField(scheduleCard.shadowRoot,"Friday");
  assert.equal(friday.value,"06:00");
  friday.value="08:00";friday.events.change();
  assert.equal(scheduleCalls.filter(x=>x.type==="robotix_multicharge/update_settings").length,priorSaves);
  find(scheduleCard.shadowRoot,"button","Save schedule").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(scheduleCalls.filter(x=>x.type==="robotix_multicharge/update_settings").at(-1).changes.ready_by_weekdays,
    {mon:"06:00",tue:"06:00",wed:"06:00",thu:"06:00",fri:"08:00"});
  find(scheduleCard.shadowRoot,"button","Schedule charging").click();
  assert.equal(cardField(scheduleCard.shadowRoot,"Friday").value,"08:00");
  find(scheduleCard.shadowRoot,"button","Cancel").click();
  assert.equal(scheduleCalls.filter(x=>x.type==="robotix_multicharge/update_settings").length,priorSaves+1);

  // FLEX-06/08/11/17: Asset-side charger assignment writes to the one
  // Charger-owned Config Entry, never to a physical switch or duplicate store.
  const assignData=JSON.parse(JSON.stringify(fixture));
  assignData.configuration_revision="revision-a";
  assignData.configuration.assets.push(
    {id:"other_car",name:"Other car",kind:"car",requested_kwh:1}
  );
  assignData.configuration.chargers.push(
    {id:"patio",name:"Patio",kind:"on_off",rated_power_kw:3.6},
    {id:"occupied",name:"Occupied",kind:"on_off",rated_power_kw:3.6,
     asset:"other_car"}
  );
  const assignmentWS=[];
  const assignReadback=JSON.parse(JSON.stringify(assignData));
  const assignCard=new Card();
  assignCard.setConfig({});
  assignCard.hass={
    user:{is_admin:true},states:{},
    callWS:async request=>{
      assignmentWS.push(request);
      if(request.type==="robotix_multicharge/update_settings"){
        const assigned=request.changes.asset;
        for(const row of assignReadback.configuration.chargers){
          if(row.id===request.target_id){
            if(assigned===null)delete row.asset;else row.asset=assigned;
          }else if(assigned&&row.asset===assigned)delete row.asset;
        }
        assignReadback.configuration_revision="revision-"+assignmentWS.length;
        return {status:"accepted_unconfirmed",expected_revision:assignReadback.configuration_revision};
      }
      return assignReadback;
    }
  };
  await new Promise(resolve=>setImmediate(resolve));
  assignCard._tab="Overview";assignCard.render();
  assert.ok(content(assignCard.shadowRoot).indexOf("Charging site")<content(assignCard.shadowRoot).indexOf("Other car"));
  assert.ok(!content(assignCard.shadowRoot).includes("Quick charger assignment"));
  const changeCharger=find(assignCard.shadowRoot,"button","Change charger");
  assert.ok(changeCharger,
    "Asset offers a direct Charger assignment action on its normal card");
  changeCharger.click();
  let choice;
  visit(assignCard.shadowRoot,x=>{
    if(x.tag==="select"&&x.attributes["aria-label"]==="Select charger")choice=x;
  });
  assert.ok(choice,"Asset-side assignment offers a real native select");
  assert.deepEqual(choice.children.map(x=>x.value),["drive","patio"],
    "Occupied Charger must not silently evict its existing Vehicle");
  choice.value="patio";
  choice.events.change();
  const assignButton=find(assignCard.shadowRoot,"button","Assign selected charger");
  assert.equal(assignButton.disabled,false);
  const assignmentRevision=assignCard._data.configuration_revision;
  assignCard._data.configuration_revision="concurrent-assignment";
  assignButton.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(assignmentWS.filter(x=>x.type==="robotix_multicharge/update_settings").length,0);
  assert.equal(assignCard._settingsFeedback.status,"rejected");
  assert.equal(choice.value,"patio");
  assignCard._data.configuration_revision=assignmentRevision;
  assignButton.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(assignmentWS.some(x=>
    x.type==="robotix_multicharge/update_settings"&&x.scope==="charger"&&
    x.target_id==="patio"&&x.changes.asset==="car"&&
    x.expected_revision==="revision-a"
  ),"Asset-side move uses existing Charger writer with optimistic revision");
  const detach=find(assignCard.shadowRoot,"button","Unassign charger");
  assert.ok(detach,"Existing selected Charger offers explicit unassign");
  detach.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(assignmentWS.some(x=>
    x.type==="robotix_multicharge/update_settings"&&x.scope==="charger"&&
    x.target_id==="patio"&&Object.hasOwn(x.changes,"asset")&&
    x.changes.asset===null
  ),"Unassign clears the authoritative Charger.asset instead of deleting Asset");
  assert.equal(assignmentWS.filter(x=>x.type==="robotix_multicharge/command").length,0,
    "Move/unassign never sends hidden physical STOP or START");
  const blockedCard=new Card();
  blockedCard.setConfig({});
  blockedCard.hass={
    user:{is_admin:true},states:{},
    callWS:async request=>{
      if(request.type==="robotix_multicharge/update_settings")
        throw new Error("CHARGER_BUSY_STOP_FIRST");
      return assignData;
    }
  };
  await new Promise(resolve=>setImmediate(resolve));
  find(blockedCard.shadowRoot,"button","Chargeable Assets").click();
  find(blockedCard.shadowRoot,"button","Change charger").click();
  let blockedChoice;
  visit(blockedCard.shadowRoot,x=>{
    if(x.tag==="select"&&x.attributes["aria-label"]==="Select charger")
      blockedChoice=x;
  });
  blockedChoice.value="patio";blockedChoice.events.change();
  find(blockedCard.shadowRoot,"button","Assign selected charger").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(content(blockedCard.shadowRoot).includes(
    "Stop charging before changing charger"),
    "Denied physical idle readback must show a concrete user action");
  assert.equal(blockedCard._settingsFeedback.status,"rejected");
  const readonlyAssign=new Card();
  readonlyAssign.setConfig({});
  readonlyAssign.hass={
    user:{is_admin:false},states:{},callWS:async()=>assignData
  };
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(find(readonlyAssign.shadowRoot,"button","Change charger"),undefined,
    "Overview read-only resident cannot edit Charger assignment");
  find(readonlyAssign.shadowRoot,"button","Chargeable Assets").click();
  assert.equal(find(readonlyAssign.shadowRoot,"button","Change charger"),undefined,
    "Resident may view assignment but may not edit Charger-owned relation");

  // UC05/11/17: the empty/uncommissioned Charger remains usable for
  // finite request preparation. Physical START is disabled until independently
  // qualified native sources exist; no fake smart-plug cable evidence.
  const minimalData=JSON.parse(JSON.stringify(fixture));
  minimalData.configuration_revision="minimal-rev-a";
  minimalData.preference_entities.chargers.plug={start:"button.registered_plug_start"};
  minimalData.configuration.assets=[];
  minimalData.configuration.chargers=[{
    id:"plug",name:"Simple charger",kind:"on_off",rated_power_kw:1.8,
    control_entity:"switch.suitable_smart_plug"
  }];
  minimalData.command_capabilities={plug:{
    manual_one_off_allowed:false,
    resident_start_allowed:false, resident_default_kind:"duration",resident_default_reason:"PHYSICAL_CONNECTION_UNVERIFIED",resident_duration_default_minutes:30,resident_goal_reasons:{duration:"PHYSICAL_CONNECTION_UNVERIFIED"},
    manual_one_off_reason:"PHYSICAL_CONNECTION_UNVERIFIED",
    start_allowed:false,stop_allowed:false
  }};
  const manualWS=[];
  const minimalCard=new Card();
  minimalCard.setConfig({});
  minimalCard.hass={
    user:{is_admin:true},states:{},
    callWS:async request=>{
      manualWS.push(request);
      if(request.type==="robotix_multicharge/command")throw Error("Legacy physical route is forbidden");
      if(request.type==="call_service"&&request.service==="charging_action"){
        const id="ctx-plug-"+manualWS.length;
        return {context:{id},response:{status:"confirmed",action:"start",charger_id:"plug",
          controller_id:minimalData.controller_id,configuration_revision:minimalData.configuration_revision,ha_context_id:id}};
      }
      return JSON.parse(JSON.stringify(minimalData));
    }
  };
  await new Promise(resolve=>setImmediate(resolve));
  let standaloneCard;
  visit(minimalCard.shadowRoot,node=>{if(node.getAttribute("data-mc-object")==="charger:plug")standaloneCard=node;});
  assert.ok(standaloneCard,"Basic Overview includes a charger without an asset");
  assert.ok(find(standaloneCard,"button","Start charging").disabled,"Unknown connection remains a real admission blocker");
  assert.ok(content(standaloneCard).includes("Connection not verified"));
  const writesBeforeOverview=manualWS.filter(r=>r.type==="call_service"&&r.service==="charging_action").length;
  find(standaloneCard,"button","Charging options").click();
  assert.ok(find(minimalCard.shadowRoot,"button","Start manual charging").disabled);
  assert.equal(manualWS.filter(r=>r.type==="call_service"&&r.service==="charging_action").length,writesBeforeOverview,"Opening a local goal editor never writes");
  find(minimalCard.shadowRoot,"button","Cancel").click();
  find(minimalCard.shadowRoot,"button","Chargers").click();
  find(minimalCard.shadowRoot,"button","Charging options").click();
  assert.ok(content(minimalCard.shadowRoot).includes("Manual charging"),
    "An unassigned Charger must show bounded manual preparation even before commissioning");
  assert.ok(content(minimalCard.shadowRoot).includes("Connection not verified"),
    "Missing native cable evidence must produce a specific HOLD, not invented Connected");
  assert.equal(find(minimalCard.shadowRoot,"button","Start manual charging").disabled,true);
  function finiteInput(card,label){
    let input;
    visit(card.shadowRoot,node=>{
      if(node.className==="field" && node.children[0]?.textContent===label)
        input=node.children[1];
    });
    return input;
  }
  const minutesInput=finiteInput(minimalCard,"Time limit (minutes)");
  assert.ok(minutesInput);
  minutesInput.value="15";
  minutesInput.events.input();
  minimalCard.render();
  assert.equal(finiteInput(minimalCard,"Time limit (minutes)").value,"15",
    "Non-executed user draft survives a normal source repaint");
  assert.equal(manualWS.filter(r=>r.type==="call_service"&&r.service==="charging_action").length,0,
    "No physical command may originate from a disabled manual setup");

  minimalData.command_capabilities.plug.manual_one_off_allowed=true;
  minimalData.command_capabilities.plug.resident_start_allowed=true;
  minimalData.command_capabilities.plug.resident_goal_reasons.duration="READY";
  minimalData.command_capabilities.plug.resident_default_reason="READY";
  minimalData.command_capabilities.plug.manual_one_off_reason="READY";
  await minimalCard.load();
  const enabledStart=find(minimalCard.shadowRoot,"button","Start manual charging");
  assert.equal(enabledStart.disabled,false,
    "Existing safe executor remains reachable once qualification succeeds");
  enabledStart.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(manualWS.some(r=>r.type==="call_service"&&r.service==="charging_action"&&
    r.target.entity_id==="button.registered_plug_start"&&r.service_data.action==="manual_start"&&r.service_data.duration_minutes===15&&r.service_data.expected_revision==="minimal-rev-a"),
    "Only a bounded real executor request can start an eligible manual session");

  // GUEST-UX-02: the selected objective alone determines readiness and request.
  minimalData.command_capabilities.plug.resident_goal_reasons={
    duration:"READY",energy:"MEASURED_ENERGY_METER_REQUIRED",budget:"BUDGET_EFFECTIVE_TARIFF_UNAVAILABLE"
  };
  await minimalCard.load();
  find(minimalCard.shadowRoot,"button","Charging options").click();
  const goalPicker=finiteInput(minimalCard,"Charging goal");
  goalPicker.value="budget";goalPicker.events.change();
  assert.equal(finiteInput(minimalCard,"Time limit (minutes)"),undefined,
    "Only the selected charging objective has a visible amount field");
  const moneyDraft=finiteInput(minimalCard,"Budget limit (€)");
  assert.ok(moneyDraft);
  moneyDraft.value="10";moneyDraft.events.input();
  assert.equal(find(minimalCard.shadowRoot,"button","Start manual charging").disabled,true);
  const beforeMoney=manualWS.filter(r=>r.type==="call_service"&&r.service==="charging_action").length;
  assert.equal(manualWS.filter(r=>r.type==="call_service"&&r.service==="charging_action").length,beforeMoney);
  minimalData.command_capabilities.plug.resident_goal_reasons.budget="READY";
  await minimalCard.load();
  assert.equal(finiteInput(minimalCard,"Budget limit (€)").value,"10");
  find(minimalCard.shadowRoot,"button","Start manual charging").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(manualWS.some(r=>r.type==="call_service"&&r.service==="charging_action"&&
    r.service_data.action==="manual_start"&&r.service_data.cost_amount===10&&r.service_data.currency==="EUR"&&r.service_data.duration_minutes===undefined),
    "Only the selected €10 objective reaches the owner-protected executor");

  // GUEST-UX-01: an ordinary Guest is created with an amount and relative
  // expiry, not a raw ISO timestamp edited by a resident.
  const guestData=JSON.parse(JSON.stringify(fixture));
  guestData.configuration.chargers.push({
    id:"guest_charger",name:"Guest Charger",kind:"on_off",
    rated_power_kw:3.6,
  });
  guestData.configuration_revision="guest-rev";
  const guestWS=[];
  const guestCard=new Card();
  guestCard.setConfig({});
  guestCard.hass={user:{is_admin:true},states:{},
    callWS:async msg=>{
      guestWS.push(msg);
      return msg.type==="robotix_multicharge/update_settings"?
        {status:"accepted_unconfirmed",expected_revision:"guest-next"}:guestData;
    }
  };
  await new Promise(resolve=>setImmediate(resolve));
  guestCard._tab="Chargeable Assets";guestCard.render();
  find(guestCard.shadowRoot,"button","Add asset").click();
  assert.ok(content(guestCard.shadowRoot).includes("Guest for"),
    "guest creation uses relative expiry rather than technical ISO text");
  function formField(card,label){
    let result;
    visit(card.shadowRoot,node=>{
      if(node.className==="field"&&node.children[0]?.textContent===label)
        result=node.children[1];
    });
    return result;
  }
  const guestName=formField(guestCard,"Asset name");
  const guestGoal=formField(guestCard,"Charging goal");
  const guestAmount=formField(guestCard,"Charging amount");
  const guestFreeCharger=formField(guestCard,"Select free charger (optional)");
  assert.ok(guestName&&guestGoal&&guestAmount&&guestFreeCharger);
  assert.deepEqual(guestFreeCharger.children.map(x=>x.value),
                   ["none","guest_charger"],
                   "one-step Guest can choose only a currently unassigned Charger");
  guestName.value="Visitor";
  formField(guestCard,"Temporary guest").value="yes";
  guestGoal.value="budget";guestAmount.value="10";
  guestFreeCharger.value="guest_charger";
  const guestRevision=guestCard._data.configuration_revision;
  guestCard._data.configuration_revision="concurrent-create";
  find(guestCard.shadowRoot,"button","Create asset").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(guestWS.filter(x=>x.type==="robotix_multicharge/update_settings").length,0);
  assert.equal(guestCard._settingsFeedback.status,"rejected");
  assert.equal(guestName.value,"Visitor");
  guestCard._data.configuration_revision=guestRevision;
  find(guestCard.shadowRoot,"button","Create asset").click();
  await new Promise(resolve=>setImmediate(resolve));
  const create=guestWS.find(x=>
    x.type==="robotix_multicharge/update_settings"&&x.action==="create");
  assert.ok(create);
  assert.equal(create.changes.requested_budget_amount,10);
  assert.equal(create.changes.requested_budget_currency,"EUR");
  assert.equal(create.changes.assign_charger_id,"guest_charger",
               "one atomic revision binds a free Charger to the new Guest");
  assert.equal(create.changes.temporary,true);
  assert.ok(Number.isFinite(Date.parse(create.changes.expires_at)),
    "Guest expiry is a real timestamp derived from selected duration");

  // A new SoC-based asset can be configured in one native settings transaction.
  const newVehicleData=JSON.parse(JSON.stringify(guestData)),newVehicleWrites=[];
  const newVehicle=new Card();newVehicle.setConfig({});
  newVehicle.hass={user:{is_admin:true},states:{
    "sensor.new_vehicle_soc":{state:"42"},"binary_sensor.new_vehicle_stale":{state:"off"}
  },callWS:async msg=>{
    if(msg.type==="robotix_multicharge/update_settings"){
      newVehicleWrites.push(msg);
      return {status:"accepted_unconfirmed",expected_revision:"new-vehicle-next"};
    }
    return newVehicleData;
  }};
  await new Promise(resolve=>setImmediate(resolve));
  newVehicle._tab="Chargeable Assets";newVehicle.render();
  find(newVehicle.shadowRoot,"button","Add asset").click();
  formField(newVehicle,"Asset name").value="New vehicle";
  formField(newVehicle,"Battery SoC sensor").value="sensor.new_vehicle_soc";
  formField(newVehicle,"Battery freshness sensor").value="binary_sensor.new_vehicle_stale";
  formField(newVehicle,"Usable battery capacity (kWh)").value="58";
  formField(newVehicle,"Charging efficiency (%)").value="90";
  formField(newVehicle,"Select free charger (optional)").value="guest_charger";
  find(newVehicle.shadowRoot,"button","Create asset").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(newVehicleWrites.length,1);
  assert.deepEqual(newVehicleWrites[0].changes,{name:"New vehicle",kind:"car",
    assign_charger_id:"guest_charger",target_soc:80,soc_entity:"sensor.new_vehicle_soc",
    soc_stale_entity:"binary_sensor.new_vehicle_stale",capacity_kwh:58,charge_efficiency:0.9});
  assert.ok(!Object.hasOwn(create.changes,"soc_entity")&&!Object.hasOwn(create.changes,"capacity_kwh"),
    "Budget guest needs no battery source or hardware data");

  // MC-17: missing battery data can be completed directly from the plan.
  const incomplete=JSON.parse(JSON.stringify(fixture));
  incomplete.configuration_revision="battery-before";
  incomplete.goal_assessments={drive:{asset_id:"car",status:"cannot_assess",
    reason:"BATTERY_CAPACITY_NOT_CONFIGURED",conditional:true}};
  const batteryWrites=[];
  const batteryCard=new Card();batteryCard.setConfig({});
  batteryCard.hass={user:{is_admin:true},states:{},callWS:async msg=>{
    if(msg.type==="robotix_multicharge/update_settings"){
      batteryWrites.push(msg);
      Object.assign(incomplete.configuration.assets[0],msg.changes);
      incomplete.configuration_revision="battery-after";
      incomplete.goal_assessments.drive={asset_id:"car",status:"achievable",
        conditional:true,required_grid_kwh:1.56,planned_grid_kwh:1.8,shortfall_grid_kwh:0};
      return {status:"accepted_unconfirmed",expected_revision:"battery-after"};
    }
    return incomplete;
  }};
  await new Promise(resolve=>setImmediate(resolve));
  batteryCard._tab="Charging Plan";batteryCard.render();
  find(batteryCard.shadowRoot,"button","Complete battery data").click();
  const cap=cardField(batteryCard.shadowRoot,"Usable battery capacity (kWh)");
  const eff=cardField(batteryCard.shadowRoot,"Charging efficiency (%)");
  assert.ok(cap&&eff);
  cap.value="20";eff.value="90";cap.events.input();eff.events.input();
  const batteryRevision=batteryCard._data.configuration_revision;
  batteryCard._data.configuration_revision="concurrent-battery";
  find(batteryCard.shadowRoot,"button","Save battery data").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(batteryWrites.length,0);
  assert.equal(batteryCard._settingsFeedback.status,"rejected");
  assert.equal(cap.value,"20");assert.equal(eff.value,"90");
  batteryCard._data.configuration_revision=batteryRevision;
  find(batteryCard.shadowRoot,"button","Save battery data").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(batteryWrites.length,1);
  assert.deepEqual(batteryWrites[0].changes,{capacity_kwh:20,charge_efficiency:0.9});
  assert.ok(content(batteryCard.shadowRoot).includes("Goal achievable by deadline"));
  batteryCard.disconnectedCallback();

  // MC-18: view preferences survive remount; never store control settings.
  const displayStore=new Map();
  global.localStorage={getItem:key=>displayStore.get(key)||null,
    setItem:(key,value)=>displayStore.set(key,value)};
  const viewCard=new Card();
  viewCard.hass={user:{id:"view-user",is_admin:true},states:{},callWS:async()=>fixture};
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(find(viewCard.shadowRoot,"button","Expert"));find(viewCard.shadowRoot,"button","Expert").click();
  assert.equal(viewCard._detailLevel,"Expert");assert.equal(viewCard._folds["plan:technical"],true);
  viewCard.selectViewRange("both","charger:drive");
  await new Promise(resolve=>setImmediate(resolve));
  const reopened=new Card();
  const viewCalls=[];
  reopened.hass={user:{id:"view-user",is_admin:true},states:{},
    callWS:async msg=>{viewCalls.push(msg);return fixture;}};
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(reopened._day,"both");
  assert.equal(reopened._detailLevel,"Expert");assert.equal(reopened._folds["plan:technical"],true);
  assert.ok(!viewCalls.some(msg=>msg.type!=="robotix_multicharge/get_plan"),"Detail level never writes settings or commands");
  reopened.setDetailLevel("Basic");assert.equal(reopened._folds["plan:technical"],false);
  assert.equal(reopened._filter,"charger:drive");
  assert.equal(viewCalls[0].day,"both");
  assert.ok(!viewCalls[0].charger_id,"restored filter is validated against current configuration");
  find(reopened.shadowRoot,"button","Charging Plan").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(reopened._filter,"","Main plan tab resets the drill-down filter");
  assert.ok(!viewCalls.at(-1).charger_id&&!viewCalls.at(-1).asset_id);
  reopened.selectViewRange("both","asset:car");
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(viewCalls.at(-1).asset_id,"car");
  assert.ok(find(reopened.shadowRoot,"button","All chargers"));
  find(reopened.shadowRoot,"button","All chargers").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(reopened._filter,"");
  reopened.selectViewRange("both","asset:car");
  await new Promise(resolve=>setImmediate(resolve));
  find(reopened.shadowRoot,"button","Overview").click();
  find(reopened.shadowRoot,"button","Charging Plan").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(reopened._filter,"");
  assert.ok(!viewCalls.at(-1).asset_id);
  assert.equal(reopened._day,"both");
  reopened.disconnectedCallback();
  const retained=viewCard._data;
  viewCard._hass={...viewCard._hass,callWS:async()=>{throw Error("timeout");}};
  await viewCard.load();
  assert.equal(viewCard._data,retained);
  assert.equal(viewCard.canManage(),false);
  assert.ok(content(viewCard.shadowRoot).includes("Last available data"));
  assert.ok(!content(viewCard.shadowRoot).includes("Install MultiCharge once"));
  viewCard.disconnectedCallback();
  delete global.localStorage;

  // A structural/config revision ends a pending local draft. It is never a
  // second persisted charge-request store or a physical session.
  minimalData.configuration_revision="minimal-rev-b";
  await minimalCard.load();
  assert.equal(minimalCard._manualEditor,"","Changed configuration invalidates an old authorization context");
  assert.equal(finiteInput(minimalCard,"Time limit (minutes)"),undefined);
  find(minimalCard.shadowRoot,"button","Charging options").click();
  assert.equal(finiteInput(minimalCard,"Time limit (minutes)").value,"30","Fresh draft uses the default, not stale input");
  const residentMinimal=new Card();
  residentMinimal.setConfig({});
  residentMinimal.hass={user:{is_admin:false},states:{},callWS:async()=>minimalData};
  await new Promise(resolve=>setImmediate(resolve));
  find(residentMinimal.shadowRoot,"button","Chargers").click();
  assert.equal(find(residentMinimal.shadowRoot,"button","Start manual charging"),undefined,
    "Resident read access never exposes admin-only manual command");

  // UC15: tariff-period native Recorder costs are explicitly indicative,
  // never displayed as a verified bill or written back to HA persistence.
  const pricedData=JSON.parse(JSON.stringify(fixture));
  pricedData.completed_sessions=[{
    charger_id:"drive",asset_id:"car",started_at:"2026-11-22T11:30:00+01:00",ended_at:"2026-11-22T12:30:00+01:00",
    actual_energy_kwh:1.5,energy_quality:"measured",cost:null,currency:null,
    cost_quality:"unknown",physical_stop_confirmed:true,
    estimated_variable_cost:0.42,estimated_variable_cost_currency:"EUR",
    estimated_variable_cost_energy_kwh:1.5,
    estimated_variable_cost_quality:"observed_power_integral_effective_tariff",
    estimated_variable_cost_basis:"indicative_variable_energy_only"
  }];
  const pricedCard=new Card();
  pricedCard.setConfig({});
  pricedCard.hass={user:{is_admin:false},states:{},
    callWS:async request=>request.history_date?{...pricedData,start:request.history_date+"T00:00:00+01:00",end:request.history_date+"T23:59:59+01:00",snapshot_at:request.history_date+"T23:59:59+01:00",actual_history_quality:"SESSION_HISTORY",active_sessions:{},observed_sessions:[]}:pricedData};
  await new Promise(resolve=>setImmediate(resolve));
  find(pricedCard.shadowRoot,"button","Chargers").click();
  find(pricedCard.shadowRoot,"button","Last charging session").click();
  await new Promise(resolve=>setImmediate(resolve));
  const pricedText=content(pricedCard.shadowRoot);
  assert.ok(pricedText.includes("Indicative variable energy cost"),
    "Multi-tariff measured power estimate must have a distinct honest label");
  assert.ok(pricedText.includes("0.42 EUR"));
  assert.ok(pricedText.includes("Power-derived estimate, not a bill"),
    "A derived variable estimate must never impersonate billed actual money");
  assert.equal(pricedData.completed_sessions[0].cost,null,
    "Read-only financial presentation cannot overwrite persisted cost");

  // UC07: native variable all-in references and spot quotes are not bills.
  const referenceData=JSON.parse(JSON.stringify(fixture));
  referenceData.observations.sources.current_price={
    quality:"ok",value:0.24,currency:"EUR",basis:"variable_reference"
  };
  const priceCard=new Card();
  priceCard.setConfig({});
  priceCard.hass={user:{is_admin:false},states:{},
    callWS:async()=>referenceData};
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(content(priceCard.shadowRoot).includes("Variable reference price"),
    "Overview must disclose native all-in prices as reference not invoices");
  referenceData.observations.sources.current_price.basis="spot";
  await priceCard.load();
  assert.ok(content(priceCard.shadowRoot).includes("Spot price"),
    "Wholesale/spot quote must not be labelled an all-in bill");

  const adjustableFixture=JSON.parse(JSON.stringify(fixture));
  adjustableFixture.configuration.chargers[0].kind="variable_current";
  Object.assign(adjustableFixture.configuration.chargers[0],{
    min_current_a:6,max_current_a:16,voltage_v:230,phase_ids:["L1"],
    min_charging_power_kw:1.84,max_charging_power_kw:3.22
  });
  Object.assign(adjustableFixture.preference_entities.chargers.drive,{
    min_charging_power_kw:"number.drive_min_kw",
    max_charging_power_kw:"number.drive_max_kw",
    set_charging_power_kw:"number.drive_set_kw"
  });
  const adjustableCard=new Card();
  adjustableCard.setConfig({});
  adjustableCard.hass={user:{is_admin:true},states:{},
    callWS:async()=>adjustableFixture};
  await new Promise(resolve=>setImmediate(resolve));
  find(adjustableCard.shadowRoot,"button","Chargers").click();
  find(adjustableCard.shadowRoot,"summary","Charger settings").click();
  const adjustableText=content(adjustableCard.shadowRoot);
  assert.ok(ownerDraftField(adjustableCard.shadowRoot,"charger:drive:min_charging_power_kw"));
  assert.ok(ownerDraftField(adjustableCard.shadowRoot,"charger:drive:max_charging_power_kw"));
  assert.ok(adjustableText.includes("Set charging power"));
  const fixedCard=new Card();
  fixedCard.setConfig({});
  fixedCard.hass={user:{is_admin:true},states:{},callWS:async()=>fixture};
  await new Promise(resolve=>setImmediate(resolve));
  find(fixedCard.shadowRoot,"button","Chargers").click();
  find(fixedCard.shadowRoot,"summary","Charger settings").click();
  assert.ok(content(fixedCard.shadowRoot).includes("On/off only"));
  // Power controls live directly in the Charger view and write ONLY the
  // MultiCharge-owned HA Number entity (never a provider Amp endpoint).
  const chargeNative=[];
  adjustableCard._hass.callService=async(domain,service,payload)=>{
    chargeNative.push({domain,service,payload});
  };
  function powerEditor(){
    let input,actions;
    visit(adjustableCard.shadowRoot,node=>{
      if(node.tag==="input"&&node.attributes["aria-label"]==="Set charging power")input=node;
    });
    assert.ok(input,"Set power is directly editable in Charger dashboard");
    visit(adjustableCard.shadowRoot,node=>{
      if((node.attributes["data-native-edit-for"]||"").split(" ").includes(input.attributes.id))actions=node;
    });
    assert.ok(actions,"Setpoint uses existing staged native editor");
    return {input,save:find(actions,"button","Save"),cancel:find(actions,"button","Cancel")};
  }
  let power=powerEditor();
  assert.ok(power.save.disabled&&power.cancel.disabled);
  power.input.value="2.30";power.input.events.change();
  assert.equal(chargeNative.length,0,"Draft must not send a physical command");
  power.cancel.click();
  assert.equal(chargeNative.length,0,"Cancel must not send a physical command");
  power=powerEditor();power.input.value="2.30";
  power.input.events.change();
  const priorSessions=adjustableCard._data.active_sessions;
  adjustableCard._data.active_sessions={drive:{started_at:"new-session"}};
  power.save.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(chargeNative.length,0,"Stale physical-session draft must not reach native Number");
  assert.equal(adjustableCard._settingsFeedback.status,"rejected");
  assert.equal(power.input.value,"2.30");
  adjustableCard._data.active_sessions=priorSessions;
  power.save.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(chargeNative[0],{
    domain:"number",service:"set_value",
    payload:{entity_id:"number.drive_set_kw",value:2.3}
  });
  assert.equal(adjustableCard._settingsFeedback.status,"accepted_unconfirmed",
    "An HA service call cannot invent physical power readback");

  const commands=[];
  const card=new Card();
  card.setConfig({});
  card.hass={user:{is_admin:true},states:{},callWS:async request=>{commands.push(request);return fixture;}};
  await new Promise(resolve=>setImmediate(resolve));
  const resident=new Card();
  const residentCommands=[];
  resident.setConfig({});
  resident.hass={user:{is_admin:false},states:{},
    callWS:async request=>{residentCommands.push(request);return fixture;}};
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(residentCommands[0].type,"robotix_multicharge/get_plan",
    "resident reads same canonical authenticated dashboard");
  assert.ok(content(resident.shadowRoot).includes("Family car"),
    "resident can see actual source-backed dashboard");
  find(resident.shadowRoot,"button","Settings").click();
  assert.ok(content(resident.shadowRoot).includes("Charging site"),
    "resident can inspect settings without admin writes");
  assert.ok(!find(resident.shadowRoot,"a"),
    "resident has no admin configuration navigation");
  assert.ok(!find(resident.shadowRoot,"button","Edit"),
    "resident cannot invoke owning HA settings controls");
  // Imported YAML is the only settings authority, even for HA admins.
  // Monitoring and qualified physical commands remain separate concerns.
  const yamlCard=new Card();
  yamlCard.setConfig({});
  yamlCard.hass={user:{is_admin:true},states:{},
    callWS:async request=>({...fixture,configuration_managed_by_yaml:true})};
  await new Promise(resolve=>setImmediate(resolve));
  yamlCard._tab="Settings";yamlCard.render();
  assert.ok(content(yamlCard.shadowRoot).includes("Legacy file-owned configuration is read-only"),
    "YAML-managed settings clearly disclose their authority");
  assert.ok(!find(yamlCard.shadowRoot,"button","Edit"),
    "YAML-managed configuration must not advertise writable settings");
  assert.ok(!find(yamlCard.shadowRoot,"button","Edit JSON"),
    "External YAML source cannot be overwritten from a second UI editor");
  assert.ok(!find(resident.shadowRoot,"button","Edit JSON"),
    "Non-admin must never access native configuration transaction");
  assert.ok(find(resident.shadowRoot,"button","Edit YAML"),
    "Editor action is discoverable even when frontend admin role is unavailable");
  find(resident.shadowRoot,"button","Edit YAML").click();
  assert.ok(content(resident.shadowRoot).includes("Save requires Home Assistant administrator permission"),"Known non-admin sees the authorization requirement without a new editor gate");
  assert.ok(find(resident.shadowRoot,"button","Save"),"Existing direct editor remains available for server authorization");
  find(resident.shadowRoot,"button","Cancel").click();
  assert.ok(find(yamlCard.shadowRoot,"button","Edit YAML"),
    "File-owned origin is visible; server authority rejects any attempted write");


  // Dashboard-only: one typed object field, one secured Config Entry writer.
  const dashboardCalls=[];
  const editorFixture=JSON.parse(JSON.stringify(fixture));
  editorFixture.configuration_revision="12345678901234567890";
  const editorCard=new Card();
  editorCard.setConfig({});
  editorCard.hass={user:{is_admin:true},states:{
    "sensor.live_price":{state:"0.23"},
    "switch.evse_a":{state:"off"},"switch.evse_b":{state:"off"},
    "binary_sensor.evse_a":{state:"off"},"binary_sensor.evse_b":{state:"on"},
    "sensor.evse_a_power":{state:"0"},"sensor.manual_power":{state:"0"}
  },callWS:async request=>{
    dashboardCalls.push(request);
    if(request.discover_charger){
      const a=request.discover_charger.control_entity==="switch.evse_a";
      return {charger_setup_draft:{device_matched:true,proposed_missing:{connected_entity:a?"binary_sensor.evse_a":"binary_sensor.evse_b",power_entity:"sensor.evse_a_power"}}};
    }
    if(request.type==="robotix_multicharge/get_plan")return editorFixture;
    if(request.type==="robotix_multicharge/yaml_configuration"){
      assert.equal(request.expected_revision,"98765432109876543210");
      assert.ok(!Object.hasOwn(request,"operation"));
      assert.ok(!Object.hasOwn(request,"reviewed_revision"));
      editorFixture.configuration=JSON.parse(request.yaml_text);
      editorFixture.configuration_revision="yaml-change-2";
      return {status:"accepted_unconfirmed",
        expected_revision:"yaml-change-2"};
    }
    assert.equal(request.type,"robotix_multicharge/update_settings");
    assert.equal(request.structural,true);
    if(request.scope==="controller"&&request.changes.name){
      editorFixture.configuration.controller.name=request.changes.name;
    }else if(request.scope==="charger"&&request.action==="create"){
      editorFixture.configuration.chargers.push({
        id:request.target_id,...request.changes,control_owner:"external",
        physical_commissioned:false
      });
    }
    editorFixture.configuration_revision="98765432109876543210";
    return {status:"accepted_unconfirmed",
      expected_revision:"98765432109876543210"};
  }};
  await new Promise(resolve=>setImmediate(resolve));
  editorCard._tab="Settings";
  editorCard._settingsOpen="Charging site";
  editorCard.render();
  const typed=ownerDraft(editorCard.shadowRoot,"controller:site");
  assert.ok(typed,"Controller has one direct owner form");
  const typedInput=find(ownerDraftField(typed,"controller:site:name"),"input");
  assert.ok(typedInput);
  typedInput.value="Updated test home";typedInput.events.change();
  find(typed,"button","Save").click();
  await new Promise(resolve=>setImmediate(resolve));
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(dashboardCalls.some(x=>x.scope==="controller"&&
    x.changes.name==="Updated test home"&&x.structural===true),
    "Dashboard Save sends one typed field to the canonical Config Entry");
  assert.equal(editorFixture.configuration.controller.name,"Updated test home");
  assert.equal(editorCard._editingField,"");
  editorCard._tab="Chargers";editorCard.render();
  const addChargerInDashboard=find(editorCard.shadowRoot,"button","Add charger");
  assert.ok(addChargerInDashboard,
    "Chargers can be created without opening Home Assistant Options");
  addChargerInDashboard.click();
  assert.ok(content(editorCard.shadowRoot).includes("Stable charger ID"));
  const createForms=[];visit(editorCard.shadowRoot,node=>{
    if(node.className==="card dashboard-create")createForms.push(node);
  });
  assert.equal(createForms.length,1);
  // Ordinary connection and metering inputs are outside advanced folds.
  assert.ok(createForms[0].children.some(node=>node.className==="owner-fields"),
    "Common source selection is directly available without opening specialist settings");
  assert.ok(createForms[0].children.some(node=>node.tagName==="DETAILS"&&!node.open),
    "Specialist wiring details are optional for ordinary on/off setup");
  const createField=label=>{
    let input;visit(createForms[0],node=>{if(node.className==="field"&&node.children[0]?.textContent===label)input=node.children[1];});return input;
  };
  const switchInput=createField("Native Charger control switch"),connectionInput=createField("Cable/connection sensor"),powerInput=createField("Actual Charger power meter");
  assert.ok(switchInput&&connectionInput&&powerInput,"Native setup fields are directly accessible");
  const writesBeforeDiscovery=dashboardCalls.filter(x=>x.type==="robotix_multicharge/update_settings").length;
  switchInput.value="switch.evse_a";switchInput.events.change();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(connectionInput.value,"binary_sensor.evse_a");
  assert.equal(powerInput.value,"sensor.evse_a_power");
  powerInput.value="sensor.manual_power";powerInput.events.change();
  switchInput.value="switch.evse_b";switchInput.events.change();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(connectionInput.value,"binary_sensor.evse_b");
  assert.equal(powerInput.value,"sensor.manual_power");
  assert.equal(dashboardCalls.filter(x=>x.type==="robotix_multicharge/update_settings").length,writesBeforeDiscovery,"Discovery does not save or actuate");
  assert.ok(!dashboardCalls.some(x=>
    String(x.type).includes("yaml_configuration")||
    String(x.type).includes("dashboard_config")),
    "Typed everyday configuration never uses raw document editors or physical commands");

  // UC02: one prefilled large editor, one direct Save into canonical Config Entry.
  editorCard._tab="Settings";editorCard._settingsOpen="";editorCard.render();
  const editYaml=find(editorCard.shadowRoot,"button","Edit YAML");
  assert.ok(editYaml,"Settings exposes the owner-requested YAML editor");
  editYaml.click();
  const yamlInput=find(editorCard.shadowRoot,"textarea");
  assert.ok(yamlInput&&yamlInput.value.includes('"controller"')&&
    yamlInput.value.includes('"chargers"'),
    "Multiline editor starts from the authoritative full configuration");
  assert.ok(yamlInput.attributes.rows==="22");
  const yamlRoot=editorCard.shadowRoot;
  const newDocument=JSON.parse(yamlInput.value);
  newDocument.controller.name="Edited complete YAML";
  yamlInput.value=JSON.stringify(newDocument,null,2);
  yamlInput.events.input();
  const saveYaml=find(yamlRoot,"button","Save");
  assert.ok(saveYaml&&!saveYaml.disabled,"Save available immediately without Review");
  assert.ok(!find(yamlRoot,"button","Review changes"),"No artificial Review step");
  // HA source refresh while typing cannot unmount or replace the textarea.
  editorCard.hass={...editorCard._hass,states:{
    "sensor.live_price":{state:"0.45"}
  }};
  assert.equal(editorCard.shadowRoot,yamlRoot);
  assert.equal(find(editorCard.shadowRoot,"textarea"),yamlInput);
  assert.equal(yamlInput.value,JSON.stringify(newDocument,null,2));
  saveYaml.click();
  await new Promise(resolve=>setImmediate(resolve));
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(editorFixture.configuration.controller.name,"Edited complete YAML");
  assert.ok(dashboardCalls.some(x=>x.type==="robotix_multicharge/yaml_configuration"&&
    x.expected_revision==="98765432109876543210"&&
    !Object.hasOwn(x,"operation")),
    "Single Save sends YAML to the same existing HA Config Entry");
  assert.ok(!find(editorCard.shadowRoot,"textarea"),
    "Editor closes only after authoritative configuration readback");
  assert.ok(!dashboardCalls.some(x=>String(x.type).includes("options/flow")),
    "YAML editing never opens the retired Home Assistant Options Flow");

  const cancelYaml=find(editorCard.shadowRoot,"button","Edit YAML");
  cancelYaml.click();
  const abandoned=find(editorCard.shadowRoot,"textarea");
  abandoned.value="not valid yet";
  abandoned.events.input();
  find(editorCard.shadowRoot,"button","Cancel").click();
  assert.ok(!find(editorCard.shadowRoot,"textarea"),
    "Explicit Cancel exits without writing an unsaved draft");
  assert.equal(editorFixture.configuration.controller.name,"Edited complete YAML");

  // A detached sidebar/card cannot leak retries or accept an old snapshot.
  const lifecycleCard=new Card();
  let resolveOld;
  const oldResponse=new Promise(resolve=>{resolveOld=resolve;});
  let lifecycleReads=0;
  const lifecycleData=JSON.parse(JSON.stringify(fixture));
  lifecycleData.configuration.controller.home_power_entity="sensor.lifecycle_home";
  lifecycleCard._hass={user:{is_admin:true},states:{},callWS:async()=>{
    lifecycleReads++;return lifecycleReads===1?oldResponse:lifecycleData;
  }};
  const oldLoad=lifecycleCard.load();
  lifecycleCard.scheduleSourceRefresh();
  lifecycleCard.disconnectedCallback();
  resolveOld(lifecycleData);
  await oldLoad;
  assert.equal(lifecycleCard._data,null,"Detached view rejects its late snapshot");
  assert.equal(lifecycleCard._refreshTimer,null);
  assert.equal(lifecycleCard._refreshPending,false);
  lifecycleCard.connectedCallback();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(lifecycleReads,2);
  assert.equal(lifecycleCard._data,lifecycleData,"Reconnect reads a fresh snapshot");
  const watch=lifecycleCard.watchedEntities();
  assert.ok(watch.includes("sensor.lifecycle_home"));
  assert.equal(lifecycleCard.watchedEntities(),watch,"Unchanged snapshot reuses watch list");
  lifecycleCard._data={...lifecycleData,configuration:{...lifecycleData.configuration,
    controller:{...lifecycleData.configuration.controller,home_power_entity:"sensor.new_home"}}};
  assert.ok(lifecycleCard.watchedEntities().includes("sensor.new_home"));
  assert.ok(!lifecycleCard.watchedEntities().includes("sensor.lifecycle_home"));
  lifecycleCard.disconnectedCallback();

  // Display-only state changes outside their owning view must not
  // request another plan; tariff and Overview updates remain live.
  {
    const scopedCard=new Card();
    let scheduled=0;
    scopedCard.scheduleSourceRefresh=()=>{scheduled++;};
    scopedCard.load=async()=>{};
    const scopedData=JSON.parse(JSON.stringify(fixture));
    Object.assign(scopedData.configuration.controller,{home_power_entity:"sensor.display_only",price_entity:"sensor.control_price"});
    scopedData.display_only_sources=["sensor.display_only"];
    scopedCard._data=scopedData;
    scopedCard._tab="Charging Plan";
    scopedCard._last=Date.now();
    const scopedStates={"sensor.display_only":{state:"1"},"sensor.control_price":{state:"0.20"}};
    scopedCard._hass={user:{is_admin:true},states:scopedStates};
    scopedCard.hass={...scopedCard._hass,states:{...scopedStates,"sensor.display_only":{state:"2"}}};
    assert.equal(scheduled,0,"Plan does not refresh on unrelated display meters");
    assert.equal(scopedCard._displayRefreshPending,true);
    scopedCard.hass={...scopedCard._hass,states:{...scopedCard._hass.states,"sensor.control_price":{state:"0.30"}}};
    assert.equal(scheduled,1,"Plan still refreshes on its tariff source");
    scopedCard._displayRefreshPending=false;
    scopedCard.hass={...scopedCard._hass,states:{...scopedCard._hass.states,
      "sensor.unrelated":{state:"1"}}};
    assert.equal(scheduled,1,"Unrelated HA state does not request another plan");
    scopedCard.hass={...scopedCard._hass};
    assert.equal(scheduled,1,"Unchanged HA state map does not request another plan");
    scopedCard.hass={...scopedCard._hass,states:{...scopedCard._hass.states,
      "sensor.control_price":{state:"0.35"},"sensor.display_only":{state:"2.5"}}};
    assert.equal(scheduled,2,"Combined source changes schedule exactly one refresh");
    assert.equal(scopedCard._displayRefreshPending,true,"Hidden display change survives simultaneous tariff change");
    scopedCard.render();
    find(scopedCard.shadowRoot,"button","Overview").click();
    assert.equal(scopedCard._tab,"Overview");
    assert.equal(scheduled,3,"Returning to Overview coalesces skipped display evidence");
    assert.equal(scopedCard._displayRefreshPending,false);
    scopedCard.hass={...scopedCard._hass,states:{...scopedCard._hass.states,"sensor.display_only":{state:"3"}}};
    assert.equal(scheduled,4,"Overview still receives actual display-source updates");
    scopedCard.disconnectedCallback();
  }

  // A dashboard opened before its runtime is ready must retry the read,
  // with no state-event dependency, command replay or page reload.
  const recoveringCard=new Card(),recoveryRequests=[];
  let runtimeReady=false,retryCallback=null,retryDelay=null;
  const realTimeout=global.setTimeout;
  recoveringCard._hass={user:{is_admin:true},states:{},callWS:async req=>{
    recoveryRequests.push(req);
    if(!runtimeReady)throw Error("NO_CONFIG_ENTRY");
    return lifecycleData;
  }};
  try{
    global.setTimeout=(fn,delay)=>{retryCallback=fn;retryDelay=delay;return {unref(){}};};
    await recoveringCard.load();
    assert.equal(recoveringCard._noEntry,true);
    assert.equal(retryDelay,30000);
    assert.equal(typeof retryCallback,"function");
    runtimeReady=true;
    retryCallback();
    await new Promise(resolve=>setImmediate(resolve));
    assert.equal(recoveringCard._noEntry,false);
    assert.equal(recoveringCard._data,lifecycleData);
    assert.ok(recoveryRequests.every(req=>req.type==="robotix_multicharge/get_plan"));
  }finally{global.setTimeout=realTimeout;recoveringCard.disconnectedCallback();}

  // UC14-UX-INPUT-PERSISTENCE-01: passive HA/Sensor refresh must never
  // unmount an editor or discard a typed field, even after input blur.
  const typingData=JSON.parse(JSON.stringify(fixture));
  typingData.configuration_revision="typed-1";
  typingData.configuration.controller.solar_power_entity="sensor.first";
  const typingCard=new Card();
  let received=typingData;
  let reads=0;
  const makeHass=power=>({
    user:{is_admin:true},
    states:{"sensor.first":{state:String(power)},"sensor.other_source":{state:"2"}},
    callWS:async message=>{
      assert.equal(message.type,"robotix_multicharge/get_plan");
      reads++;return received;
    }
  });
  typingCard.hass=makeHass(1);
  await new Promise(resolve=>setImmediate(resolve));
  typingCard._tab="Settings";
  typingCard._settingsOpen="Sources & bindings";
  typingCard.render();
  const inputPanel=ownerDraft(typingCard.shadowRoot,"controller:site");
  assert.ok(inputPanel,"Settings has direct grouped owner form");
  const typedDraft=find(ownerDraftField(inputPanel,"controller:site:solar_power_entity"),"select");
  assert.ok(typedDraft);
  typedDraft.value="sensor.other_source";
  typingCard.shadowRoot.activeElement=typedDraft;
  const originalNodes=typingCard.shadowRoot.children;
  received={...typingData,observations:{
    ...typingData.observations,sources:{tariff_quality:"SOURCE_LATE"}
  }};
  const before=reads;
  typingCard.hass=makeHass(2);
  await typingCard.load();
  assert.ok(reads>before,"A source refresh still fetches new real data");
  assert.equal(typingCard._data.observations.sources.tariff_quality,"SOURCE_LATE");
  assert.equal(typingCard.shadowRoot.children,originalNodes,
    "Focus must retain the exact DOM and keyboard during background source refresh");
  assert.equal(typedDraft.value,"sensor.other_source");
  assert.equal(ownerDraftField(typingCard.shadowRoot,"controller:site:solar_power_entity"),ownerDraftField(inputPanel,"controller:site:solar_power_entity"),
    "The open editor never auto closes");
  typingCard.shadowRoot.activeElement=null;
  typingCard.shadowRoot.events.input({target:{tagName:"INPUT"}});
  await typingCard.load();
  assert.equal(typingCard.shadowRoot.children,originalNodes,
    "Dirty data remains mounted even after the keyboard loses focus");
  // The actual 350ms coalescing timer must not cause a redraw either.
  typingCard.scheduleSourceRefresh();
  await new Promise(resolve=>setTimeout(resolve,420));
  assert.equal(typingCard.shadowRoot.children,originalNodes);
  assert.equal(typedDraft.value,"sensor.other_source");
  // A user-initiated Cancel or navigation is the only exit from an edit.
  typingCard._editingField="";
  typingCard.render();
  assert.notEqual(typingCard.shadowRoot.children,originalNodes,
    "Explicit Cancel allows a fresh paint");
  assert.equal(typingCard._unsavedInput,false);
  // Every form family uses the same source-safe repaint path, including
  // always-visible native Number fields and new Guest/Charger forms.
  typingCard._settingsOpen="Charging site";
  typingCard.render();
  let nativeNumberInput;
  visit(typingCard.shadowRoot,node=>{
    if(node.tag==="input"&&node.attributes.type==="number"&&node.value===String(typingCard._data.configuration.controller.max_parallel))
      nativeNumberInput=node;
  });
  assert.ok(nativeNumberInput,"Contextual site number editor exists in owning view");
  nativeNumberInput.value="9";
  typingCard.shadowRoot.activeElement=nativeNumberInput;
  const numberNodes=typingCard.shadowRoot.children;
  await typingCard.load();
  assert.equal(typingCard.shadowRoot.children,numberNodes,
    "A focused native number survives source-only updates");
  typingCard.shadowRoot.events.input({target:{tagName:"INPUT"}});
  typingCard.shadowRoot.activeElement=null;
  await typingCard.load();
  assert.equal(nativeNumberInput.value,"9",
    "A blurred but dirty native number is never reset by passive refresh");

  typingCard._tab="Chargeable Assets";
  typingCard._assetEditor="new";
  typingCard.render();
  let guestForm;
  visit(typingCard.shadowRoot,node=>{
    if(node.tag==="form"&&content(node).includes("Add a chargeable asset"))
      guestForm=node;
  });
  assert.ok(guestForm);
  const pendingGuestName=find(guestForm,"input");
  pendingGuestName.value="A slow guest name";
  const guestNodes=typingCard.shadowRoot.children;
  await typingCard.load();
  assert.equal(typingCard.shadowRoot.children,guestNodes,
    "New Guest form must stay mounted with an unsubmitted name");
  assert.equal(pendingGuestName.value,"A slow guest name");

  typingCard._tab="Chargers";
  typingCard._createCharger=true;
  typingCard.render();
  let chargerForm;
  visit(typingCard.shadowRoot,node=>{
    if(node.className==="card dashboard-create")chargerForm=node;
  });
  assert.ok(chargerForm);
  const chargerName=find(chargerForm,"input");
  chargerName.value="My new charger";
  const chargerNodes=typingCard.shadowRoot.children;
  await typingCard.load();
  assert.equal(typingCard.shadowRoot.children,chargerNodes,
    "New Charger form must stay mounted during sensor refresh");
  assert.equal(chargerName.value,"My new charger");

  typingCard._createCharger=false;
  typingCard.render();
  const normalNodes=typingCard.shadowRoot.children;
  await typingCard.load();
  assert.notEqual(typingCard.shadowRoot.children,normalNodes,
    "After explicit form close, idle tab source refresh must resume");
  typingCard.disconnectedCallback();

  // The native sidebar forwards HA's authenticated hass object to the
  // same canonical card and exposes all five tabs to a non-admin resident.
  const residentPanel=new Panel();
  const residentPanelCalls=[];
  residentPanel.hass={user:{is_admin:false},states:{},
    callWS:async request=>{residentPanelCalls.push(request);return fixture;}};
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(residentPanelCalls[0]?.type,"robotix_multicharge/get_plan");
  assert.equal(residentPanel._card._data,fixture);
  for(const view of ["Overview","Charging Plan","Chargeable Assets","Chargers","Finance & Consumption","Settings"]){
    residentPanel._card._tab=view;
    residentPanel._card.render();
    assert.ok(content(residentPanel._card.shadowRoot).length>0,
      "resident sidebar renders "+view);
  }
  assert.equal(residentPanelCalls.filter(r=>r.type!=="robotix_multicharge/get_plan").length,0,"Finance navigation never writes");
  assert.ok(commands.length>0);
  assert.equal(commands[0].type,"robotix_multicharge/get_plan");
  // A newly installed Controller with no Chargers must not show an empty
  // hour grid, tariff legend or fictitious missing-measurement incident.
  const emptyCard=new Card();
  emptyCard.setConfig({});
  emptyCard.hass={user:{is_admin:true},states:{},callWS:async()=>({
    ...fixture,configuration:{
      controller:{id:"home",name:"Home charging",mode:"Off",max_parallel:1},
      assets:[],chargers:[]
    },slots:[],forecast_slots:[],measured_slots:[],price_slots:[]
  })};
  await new Promise(resolve=>setImmediate(resolve));
  emptyCard._tab="Charging Plan";emptyCard.render();
  assert.ok(content(emptyCard.shadowRoot).includes("No charging points"),
    "Empty charging plan explains why there is no chart");
  emptyCard._tab="Chargers";emptyCard.render();
  assert.ok(find(emptyCard.shadowRoot,"button","Add charger"),
    "Empty setup is completed in dashboard, not HA Options");
  emptyCard._tab="Charging Plan";emptyCard.render();
  assert.ok(!find(emptyCard.shadowRoot,"svg"),
    "Empty charging plan does not render a fictitious plot");
  assert.ok(!content(emptyCard.shadowRoot).includes("Measured power unavailable"),
    "Empty charging plan does not claim a missing measurement incident");
  emptyCard._tab="Overview";emptyCard.render();
  assert.ok(content(emptyCard.shadowRoot).includes("Configure a charger to begin"),
    "Empty overview states the necessary next action");
  assert.ok(find(emptyCard.shadowRoot,"button","Add charger"),
    "Empty overview opens the actual MultiCharge Charger setup form");
  assert.ok(!content(emptyCard.shadowRoot).includes("No data"),
    "Empty overview does not misrepresent unconfigured site as failed readings");
  assert.ok(!require("node:fs").readFileSync(
    require("node:path").join(__dirname,
      "../custom_components/robotix_multicharge/frontend/robotix-multicharge.js"),
    "utf8").includes("mcIdentityColor"),
    "plan colors only use the owning Charger or ChargeableAsset preference");
  assert.ok(content(card.shadowRoot).includes("Family car"));
  assert.ok(content(card.shadowRoot).includes("2.30 kW"));
  find(card.shadowRoot,"button","Charging Plan").click();
  const apexRegions=[];
  visit(card.shadowRoot,node=>{
    if(node.attributes?.["data-chart-engine"]==="apexcharts-3.49.1")
      apexRegions.push(node);
  });
  assert.ok(apexRegions.length>=1,
    "Locally packaged ApexCharts power-price and native Charger timelines configured");
  assert.ok(apexRegions.every(node=>node.attributes["role"]==="img"),
    "Every interactive chart includes a readable alternative");

  // UX-ROW-03 aggregate power-price chart: one combined
  // timeline above every dynamic asset/Charger row, no static site IDs.
  assert.ok(find(card.shadowRoot,"button","48h"),
    "Today, Tomorrow and 48h period choice must be visible");
  let combined=[];
  visit(card.shadowRoot,node=>{
    if(String(node.className||"").split(" ").includes("combined-plan"))combined.push(node);
  });
  assert.equal(combined.length,1,
    "exactly one power/price overview, not separate duplicate graphs");
  assert.ok(content(combined[0]).includes("All charging · Power & price"));
  assert.ok(content(card.shadowRoot).includes("Charging per vehicle and charger"));
  assert.ok(content(card.shadowRoot).includes("Driveway · Family car"),"Lane retains context without mixed owner chart labels");
  find(card.shadowRoot,"button","48h").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(commands.at(-1).day,"both",
    "48h uses one native read-only HA query, not a second price source");
  const multiPlan=JSON.parse(JSON.stringify(fixture));
  multiPlan.configuration.chargers=[
    ...fixture.configuration.chargers,
    ...Array.from({length:9},(_,i)=>({
      id:"charger_"+(i+2),name:"Charger "+(i+2),
      kind:"on_off",rated_power_kw:3.6,phase_count:1,
      asset:i%2===0?"car":undefined
    }))
  ];
  multiPlan.price_slots=[
    {start:"2026-11-22T12:00:00+01:00",
     end:"2026-11-22T12:15:00+01:00",
     price_per_kwh:0.24,currency:"EUR",basis:"spot"},
    {start:"2026-11-22T12:15:00+01:00",
     end:"2026-11-22T12:30:00+01:00",
     price_per_kwh:0.10,currency:"EUR",basis:"spot"}
  ];
  multiPlan.actual_slots=[{
    charger_id:"drive",asset_id:null,
    start:"2026-11-22T12:00:00+01:00",
    end:"2026-11-22T12:15:00+01:00",
    actual_power_kw:2.2,
    asset_provenance:"unattributed_charger_actual",
    quality:"measured_power_integral",
  }];
  const many=new Card();many.setConfig({});
  many.hass={user:{is_admin:false},states:{},callWS:async()=>multiPlan};
  await new Promise(resolve=>setImmediate(resolve));
  many._tab="Charging Plan";many.render();
  let lanes=[],plot;
  visit(many.shadowRoot,node=>{
    if(node.className==="plan-lane")lanes.push(node);
    if(String(node.className||"").split(" ").includes("combined-plan"))plot=node;
  });
  assert.equal(lanes.length,10,
    "All 10 real Charger objects get their own dynamic detail lane");
  assert.ok(content(plot).includes("spot · EUR/kWh"),
    "Price is explicitly marked as spot and never an invoice");
  assert.ok(content(plot).includes("Actual and planned charging"),
    "Resident chart explains actual and planned without exposing engineering series");
  assert.ok(content(plot).includes("Planned shows expected draw or the confirmed charging limit, not measured power."));
  let residentPlot;
  visit(plot,node=>{if(node._mcSignature)residentPlot=node;});
  const residentOptions=JSON.parse(residentPlot._mcSignature);
  assert.ok(residentOptions._mcLegendOwners.some(x=>x.key==="unidentified"&&x.label==="Vehicle unknown"),"Unattributed history uses a single anonymous vehicle legend, not today's assignment");
  assert.ok(!residentOptions._mcLegendOwners.some(x=>x.label.includes("Driveway")),"Vehicle legend contains no Charger labels");
  let perspective;visit(many.shadowRoot,node=>{if(node.attributes["aria-label"]==="Group by")perspective=node;});
  assert.ok(perspective);perspective.value="charger";perspective.events.change();
  let chargerPlot;visit(many.shadowRoot,node=>{if(node._mcSignature&&node.attributes["aria-label"]==="MultiCharge combined power and price")chargerPlot=node;});
  const chargerOptions=JSON.parse(chargerPlot._mcSignature);
  assert.ok(chargerOptions._mcLegendOwners.some(x=>x.key==="charger:drive"&&x.label==="Driveway"));
  assert.ok(!chargerOptions._mcLegendOwners.some(x=>x.label.includes("Vehicle unknown")||x.label.includes("Family car")));
  assert.ok(chargerOptions.series.some(x=>x.name.startsWith("Actual ·")&&x.data.some(p=>p.y===2.2)),"Anonymous physical measurements retained in Charger view");
  many._planPerspective=null;many.render();
  assert.ok(residentOptions.series.some(x=>x.name.startsWith("Actual ·")&&x.data.some(p=>p.y===2.2)),
    "Actual measured kW remains independent and is not relabeled as a plan");
  assert.ok(!residentOptions.series.some(x=>/^(Proposed|Accepted) ·/.test(x.name)),
    "Default view has a single planned projection rather than duplicate technical series");
  const savedSlots=multiPlan.slots;
  multiPlan.slots=[{charger_id:"drive",asset_id:"car",start:"2026-11-22T13:00:00+01:00",end:"2026-11-22T13:15:00+01:00",proposed_power_kw:3.6,accepted_power_kw:null},
    {charger_id:"drive",asset_id:"car",start:"2026-11-22T13:05:00+01:00",end:"2026-11-22T13:10:00+01:00",accepted_power_kw:1.4},
    {charger_id:"drive",asset_id:"car",start:"2026-11-22T13:10:00+01:00",end:"2026-11-22T13:15:00+01:00",accepted_power_kw:0}];
  many.render();
  let mergedPlot;visit(many.shadowRoot,node=>{if(node._mcSignature&&node.attributes["aria-label"]==="MultiCharge combined power and price")mergedPlot=node;});
  const mergedSeries=JSON.parse(mergedPlot._mcSignature).series.filter(x=>x.name.startsWith("Planned ·"));
  assert.equal(mergedSeries.length,1,"Overlapping accepted/proposed intervals must have one resident projection");
  for(const [minute,power] of [[0,3.6],[5,1.4],[10,0]]){
    const stamp=Date.parse("2026-11-22T13:"+String(minute).padStart(2,"0")+":00+01:00");
    assert.deepEqual(mergedSeries[0].data.filter(x=>x.x===stamp).map(x=>x.y),[power],"Accepted zero and mid-quarter boundaries retain authority");
  }
  multiPlan.slots=savedSlots;
  many._folds["plan:technical"]=true;many.render();
  let expertPlot;
  visit(many.shadowRoot,node=>{if(node._mcSignature&&node.attributes["aria-label"]==="MultiCharge combined power and price")expertPlot=node;});
  assert.ok(expertPlot&&JSON.parse(expertPlot._mcSignature).series.some(x=>x.name.startsWith("Measured ·")),
    "Expert chart preserves separately named physical evidence");
  many._folds["plan:technical"]=false;many.render();
  assert.ok(content(many.shadowRoot).includes("vehicle may be unknown"),
    "Charger metering is shown without fabricating historical Vehicle identity");
  const savedActual=multiPlan.actual_slots;
  multiPlan.actual_slots=[{...savedActual[0],actual_power_kw:2.5,asset_portions:[
    {start:"2026-11-22T12:00:00+01:00",end:"2026-11-22T12:05:00+01:00",
      asset_id:"retired_car",asset_provenance:"confirmed_closed_session",
      quality:"measured_power_integral",actual_power_kw:2},
    {start:"2026-11-22T12:05:00+01:00",end:"2026-11-22T12:15:00+01:00",
      asset_id:null,asset_provenance:"unattributed_charger_actual",
      quality:"measured_power_integral",actual_power_kw:2.75}
  ]},{charger_id:"drive",asset_id:"car",asset_provenance:"confirmed_closed_session",
    start:"2026-11-22T12:15:00+01:00",end:"2026-11-22T12:30:00+01:00",
    quality:"measured_energy_delta",actual_power_kw:1.1}];
  many.render();
  let portionPlot;
  visit(many.shadowRoot,node=>{if(node._mcSignature&&node.attributes["aria-label"]==="MultiCharge combined power and price")portionPlot=node;});
  const portionSeries=JSON.parse(portionPlot._mcSignature).series;
  assert.ok(portionSeries.some(x=>x.name.includes("retired_car")&&x.data.some(p=>p.y===2)),
    "Retired vehicle identity and exact portion survive resident projection");
  assert.ok(portionSeries.some(x=>x.name.startsWith("Actual ·")&&x.data.some(p=>p.y===2.75)));
  assert.ok(!portionSeries.some(x=>x.name.startsWith("Actual ·")&&x.data.some(p=>p.y===2.5)),
    "Never plot both a physical parent and its disjoint portions");
  assert.ok(portionSeries.some(x=>x.name.startsWith("Meter-derived average ·")&&x.data.some(p=>p.y===1.1)));
  multiPlan.actual_slots=savedActual;
  multiPlan.observations.sources.tariff_tomorrow_quality="INTERVAL_COVERAGE_INCOMPLETE";
  many.render();
  assert.ok(content(many.shadowRoot).includes("Tomorrow · Future tariff intervals · Interval coverage incomplete"),
    "Invalid tomorrow is disclosed even while today has valid price slots");
  assert.ok(content(many.shadowRoot).includes("spot · EUR/kWh"),
    "Tomorrow coverage warning must preserve today's valid chart");
  const last=multiPlan.configuration.chargers[9];
  assert.ok(content(many.shadowRoot).includes(last.name),
    "Last Charger lane remains available; no four-fixed-charger limit");
  multiPlan.price_slots=[];
  many.render();
  let without;
  visit(many.shadowRoot,node=>{
    if(String(node.className||"").split(" ").includes("combined-plan"))without=node;
  });
  assert.ok(content(without).includes("Price unavailable"),
    "No missing price is silently rendered as zero");
  assert.ok(!content(without).includes("spot · EUR/kWh"),
    "Expired or removed price has no stale implicit displayed tariff");
  multiPlan.price_slots=[];
  multiPlan.configuration.chargers=[];
  many.render();
  assert.ok(content(many.shadowRoot).includes("No charging points"),
    "0-Charger overview shows setup rather than inventing power lanes");

  assert.ok(content(card.shadowRoot).includes("Vehicle + Charger"),
    "Plan offers the user vehicle, charger or combined labels");
  assert.ok(content(card.shadowRoot).includes("Indicative forecasting"),
    "Indication is independently configurable");
  assert.ok(content(card.shadowRoot).includes("Measured power unavailable"));
  assert.ok(!content(card.shadowRoot).includes("3.6 kW actually charged"),
            "future proposal must never be presented as real charging");
  for(const [label,field] of [["Show labels","plan_label_mode"],["Color by","plan_color_by"],["Indicative forecasting","show_indicative_forecast"]]){
    let edit;
    visit(card.shadowRoot,x=>{if(x.tag==="button"&&x.attributes["aria-label"]==="Edit "+label)edit=x;});
    assert.ok(edit,label+" has contextual edit");
    edit.click();
    let panel;
    visit(card.shadowRoot,x=>{if(x.attributes["data-edit-field"]==="controller:site:"+field)panel=x;});
    assert.ok(panel&&find(panel,"select")&&find(panel,"button","Save")&&find(panel,"button","Cancel"),label+" uses typed Save/Cancel");
    find(panel,"button","Cancel").click();
  }
  fixture.forecast_assumptions={
    drive:{asset_id:"car",charger_id:"drive",
           assumption:"IF_CONNECTED_NOW",assumed_connection_at:fixture.start}
  };
  fixture.forecast_slots=[{
    charger_id:"drive",asset_id:"car",
    start:"2026-11-22T13:00:00+01:00",
    end:"2026-11-22T13:15:00+01:00",
    indicative_power_kw:3.6,status:"indicative_only",
    may_execute:false,reserves_capacity:false
  }];
  const firm=fixture.slots;
  fixture.slots=[];
  fixture.observations.chargers.drive.connected={quality:"ok",value:false};
  card.render();
  assert.ok(content(card.shadowRoot).includes("Indicative · Disconnected"),
    "Disconnected asset is visible as explicitly hypothetical forecasting");
  assert.ok(content(card.shadowRoot).includes("Not reserved"),
    "Forecast must never imply a power reservation");
  const planHosts=[];
  visit(card.shadowRoot,node=>{if(node.attributes?.["data-chart-engine"])planHosts.push(node);});
  assert.equal(planHosts.length,1,"Only main chart is mounted by default");
  let detailChart;visit(card.shadowRoot,node=>{if(node.attributes["data-disclosure"]==="plan:chart:drive")detailChart=node;});
  assert.ok(detailChart&&!detailChart.open,"Detailed chart is initially closed");
  detailChart.open=true;detailChart.events.toggle();
  planHosts.length=0;visit(card.shadowRoot,node=>{if(node.attributes?.["data-chart-engine"])planHosts.push(node);});
  assert.equal(planHosts.length,2,"Individual chart mounts only when opened");
  for(const host of planHosts){
    const options=JSON.parse(host._mcSignature);
    assert.equal(options.xaxis.min,Date.parse(fixture.start));
    assert.equal(options.xaxis.max,Date.parse(fixture.end));
    const ix=options.series.findIndex(s=>s.name.includes("Indicative"));
    assert.ok(ix>=0);
    assert.equal(options.colors[ix],"#B05D81");
    const points=options.series[ix].data.filter(p=>p.y===3.6);
    assert.equal(points.length,2);
    assert.equal(points[1].x-points[0].x,899999,"Single quarter has real width");
  }
  assert.ok(!content(card.shadowRoot).includes("3.6 kW actually charged"),
    "Disconnection forecast must not become measured charging");
  // All graphs share backend-selected civil-day bounds, even if goal
  // horizons/deadlines differ. Verify cross-midnight, DST and charger color.
  const originalRange=[fixture.start,fixture.end], originalForecast=fixture.forecast_slots;
  const previousGoals=fixture.goal_assessments;
  const previousColor=fixture.configuration.controller.plan_color_by;
  for(const [start,end,slotStart,slotEnd] of [
    ["2026-11-22T00:00:00+01:00","2026-11-24T00:00:00+01:00",
     "2026-11-23T00:00:00+01:00","2026-11-23T00:15:00+01:00"],
    ["2026-10-25T00:00:00+02:00","2026-10-26T00:00:00+01:00",
     "2026-10-25T02:00:00+01:00","2026-10-25T02:15:00+01:00"],
    ["2026-03-29T00:00:00+01:00","2026-03-30T00:00:00+02:00",
     "2026-03-29T03:00:00+02:00","2026-03-29T03:15:00+02:00"]
  ]){
    fixture.start=start;fixture.end=end;
    fixture.configuration.controller.plan_color_by="charger";
    fixture.forecast_slots=[{charger_id:"drive",asset_id:"car",start:slotStart,end:slotEnd,
      indicative_power_kw:3.6,may_execute:false,reserves_capacity:false}];
    fixture.goal_assessments={drive:{asset_id:"car",status:"achievable",conditional:true,
      timeline_start:slotStart,timeline_end:slotEnd,deadline:slotEnd,
      timeline_windows:[{start:slotStart,end:slotEnd}]}};
    card.render();
    const ranges=[], bars=[];
    visit(card.shadowRoot,node=>{
      if(node.attributes?.["data-range-start"])ranges.push(node);
      if(String(node.className||"").startsWith("goal-window"))bars.push(node);
    });
    assert.equal(ranges.length,3,"Combined, lane and bar all share one range");
    assert.ok(ranges.every(node=>node.attributes["data-range-start"]===String(Date.parse(start))&&
      node.attributes["data-range-end"]===String(Date.parse(end))));
    assert.equal(bars.length,1);
    assert.equal(bars[0].style.background,"#32816E");
    const width=parseFloat(bars[0].style.width);
    assert.ok(Math.abs(width-100*900000/(Date.parse(end)-Date.parse(start)))<1e-8);
    for(const host of ranges.filter(n=>n._mcSignature)){
      const opts=JSON.parse(host._mcSignature);
      assert.equal(opts.colors[opts.series.findIndex(s=>s.name.includes("Indicative"))],"#32816E");
      assert.equal(opts.chart.zoom.enabled,false);
      assert.equal(opts.xaxis.tickAmount,4);
    }
  }
  [fixture.start,fixture.end]=originalRange;
  fixture.configuration.controller.plan_color_by=previousColor;
  fixture.goal_assessments=previousGoals;fixture.forecast_slots=originalForecast;
  fixture.slots=firm;
  fixture.forecast_slots=[];
  fixture.forecast_assumptions={};
  fixture.observations.chargers.drive.connected={quality:"ok",value:true};
  find(card.shadowRoot,"button","Tomorrow").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(commands.at(-1).day,"tomorrow");
  find(card.shadowRoot,"button","Chargeable Assets").click();
  assert.ok(content(card.shadowRoot).includes("Family car"));
  assert.ok(content(card.shadowRoot).includes("20%"));
  (find(card.shadowRoot,"summary","Asset settings")||find(card.shadowRoot,"summary","Charger settings")||find(card.shadowRoot,"button","Details")).click();
  assert.ok(ownerDraftField(card.shadowRoot,"asset:car:target_soc"),
    "Asset dashboard directly presents user 80% target");
  assert.ok(find(card.shadowRoot,"button","Schedule charging"),
    "Daily/weekly recurrence is on the Asset dashboard, not Options Flow");
  assert.ok(ownerDraftField(card.shadowRoot,"asset:car:ready_by"),
    "HA device-owned Ready By is directly editable within the owning form");
  find(card.shadowRoot,"button","Chargers").click();
  assert.ok(content(card.shadowRoot).includes("Driveway"));
  assert.ok(content(card.shadowRoot).includes("2.30 kW"));
  const residentNativeCalls=[];
  card._hass.callService=async(domain,service,args)=>{residentNativeCalls.push({domain,service,...args});};
  fixture.command_capabilities={drive:{
    pause_allowed:true,stop_allowed:true,paused:false,control_mode:"Automatic"
  }};
  card.render();
  assert.ok(!find(card.shadowRoot,"button","Pause charging"),"Pause is a technical transition, not a resident quick action");
  fixture.command_capabilities.drive={stop_allowed:false,stop_request_allowed:true,
    resident_default_reason:"NATIVE_SWITCH_UNAVAILABLE",control_mode:"Unknown",
    control_source_reason:"CONTROL_SOURCE_UNAVAILABLE",recovery_required:true};
  card.render();
  assert.ok(find(card.shadowRoot,"button","Start charging").disabled,"Control loss cannot authorize START");
  assert.ok(!find(card.shadowRoot,"button","Stop charging").disabled,"Authorized STOP hold remains available without physical confirmation");
  assert.ok(content(card.shadowRoot).includes("Previous command unresolved"));
  assert.equal(residentNativeCalls.length,0);
  fixture.command_capabilities.drive={pause_allowed:true,stop_allowed:true,paused:false,control_mode:"Automatic"};
  card.render();
  const pause=find(card.shadowRoot,"button","Stop charging");
  assert.ok(pause&&!pause.disabled,"Resident Stop uses durable hold");
  pause.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(residentNativeCalls.at(-1),{domain:"button",service:"press",entity_id:"button.registered_drive_stop"});
  fixture.command_capabilities={drive:{
    resume_allowed:true,paused:true,start_allowed:false,auto_allowed:true,control_mode:"Stopped"
  }};
  card.render();
  const resume=find(card.shadowRoot,"button","Auto");
  assert.ok(resume&&!resume.disabled,"Stopped Charger exposes Auto");
  resume.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(residentNativeCalls.at(-1),{domain:"button",service:"press",entity_id:"button.registered_drive_auto"});
  fixture.command_capabilities={};
  card.render();
  const addCharger=find(card.shadowRoot,"button","Add charger");
  assert.ok(addCharger,
    "Add Charger is configured entirely through this dashboard");
  find(card.shadowRoot,"button","Settings").click();
  card._settingsOpen="";card.render();
  for(const name of ["Charging site","Sources & bindings","Charging strategy",
                     "Safety & limits","Integrations"]){
    assert.ok(content(card.shadowRoot).includes(name),name);
  }

  assert.ok(find(card.shadowRoot,"button","Edit YAML"),
    "Admin Settings must expose complete YAML editor next to typed fields");
  assert.ok(!content(card.shadowRoot).includes("/config/packages/multicharge.yaml"),
    "No YAML package is required to configure standalone MultiCharge");
  const controllerEditor=ownerDraft(card.shadowRoot,"controller:site");
  for(const field of ["solar_power_entity","home_power_entity","grid_power_entity","solar_surplus_entity","price_entity","current_price_entity","export_price_entity","name","phase_limits_a","max_power_kw","mode"]){
    const fields=[];visit(controllerEditor,node=>{if(node.attributes["data-owner-field"]==="controller:site:"+field)fields.push(node);});
    assert.equal(fields.length,1,"Controller setting has exactly one field: "+field);
  }
  assert.ok(!find(controllerEditor,"button","Edit"),"No per-field Edit buttons");
  const nativeCalls=[];
  card._hass.callService=async(domain,action,args)=>{
    nativeCalls.push({domain,action,args});
    assert.equal(domain,"select");
    assert.equal(action,"select_option");
    if(args.entity_id==="select.site_mode"){
      assert.equal(args.option,"economy");
      fixture.configuration.controller.mode="Economy";
    } else if(args.entity_id==="select.car_color"){
      fixture.configuration.assets[0].plan_color=args.option;
    } else if(args.entity_id==="select.drive_color"){
      fixture.configuration.chargers[0].plan_color=args.option;
    } else if(args.entity_id==="select.drive_vehicle"){
      fixture.configuration.chargers[0].asset=
        args.option==="none"?undefined:"car";
    }
  };
  card._tab="Overview";card.render();
  const modeButton=find(card.shadowRoot,"button","Economy");
  assert.ok(modeButton,"charging mode available as an owning native HA select");
  modeButton.click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(nativeCalls.some(c=>c.args.entity_id==="select.site_mode"&&
    c.args.option==="economy"),"native select owner receives strategy");
  card._tab="Chargeable Assets";card._open="";card.render();
  (find(card.shadowRoot,"summary","Asset settings")||find(card.shadowRoot,"summary","Charger settings")||find(card.shadowRoot,"button","Details")).click();
  assert.ok(find(card.shadowRoot,"select"),"vehicle offers a native color choice");
  const typedPriority=ownerDraft(card.shadowRoot,"asset:car");
  const priorityFields=[];
  visit(typedPriority,node=>{if(node.attributes["data-owner-field"]==="asset:car:priority")priorityFields.push(node);});
  assert.equal(priorityFields.length,1,"Exactly one direct priority field per owner");
  const priority=find(priorityFields[0],"input");
  priority.value="3";priority.events.change();
  assert.ok(find(typedPriority,"button","Save")&&find(typedPriority,"button","Cancel"));
  const priorRevision=card._data.configuration_revision;
  const priorWS=card._hass.callWS;
  let staleWrites=0;
  card._hass.callWS=async request=>{if(request.type==="robotix_multicharge/update_settings")staleWrites++;return priorWS(request);};
  card._data.configuration_revision="concurrent-edit";
  find(typedPriority,"button","Save").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(staleWrites,0,"An open typed form must not silently overwrite a newer configuration");
  assert.equal(card._settingsFeedback.status,"rejected");
  assert.ok(content(typedPriority).includes("Settings changed; refresh and retry"));
  assert.equal(priority.value,"3","Rejected draft retains entered value");
  card._data.configuration_revision=priorRevision;
  card._hass.callWS=priorWS;
  find(typedPriority,"button","Cancel").click();
  assert.ok(ownerDraftField(card.shadowRoot,"asset:car:ready_by"));
  assert.ok(ownerDraftField(card.shadowRoot,"asset:car:plan_color"));
  card._tab="Chargers";card._open="";card.render();
  const assignmentEdit=()=>{let button;visit(card.shadowRoot,node=>{if(node.attributes["data-edit-assignment"]==="drive")button=node;});return button;};
  assert.ok(assignmentEdit(),"Assignment has a direct Edit action");
  const beforeAssignment=nativeCalls.length;
  assignmentEdit().click();
  let emptyCancel;visit(card.shadowRoot,node=>{if(node.attributes["data-native-edit-for"]==="mc-vehicle-drive")emptyCancel=find(node,"button","Cancel");});
  assert.ok(emptyCancel&&!emptyCancel.disabled);emptyCancel.click();
  assert.equal(nativeCalls.length,beforeAssignment,"Open and cancel unchanged assignment must not write");
  assignmentEdit().click();
  const quicks=[];
  visit(card.shadowRoot,node=>{
    if(node.tag==="select"&&node.attributes?.["data-quick-assignment"]==="drive")
      quicks.push(node);
  });
  assert.equal(quicks.length,1,
    "Charger chosen vehicle must be editable without opening Details");
  assert.equal(quicks[0].value,"Family car");
  quicks[0].value="none";saveNativeDraft(card,quicks[0],nativeCalls);
  await new Promise(resolve=>setImmediate(resolve));
  assert.ok(nativeCalls.some(x=>x.args.entity_id==="select.drive_vehicle"&&
    x.args.option==="none"),
    "Quick vehicle None selection must use real native HA Charger Select Entity");
  card._tab="Overview";card._open="";card.render();
  const overviewQuicks=[];
  visit(card.shadowRoot,node=>{
    if(node.tag==="select"&&node.attributes?.["data-quick-assignment"]==="drive")
      overviewQuicks.push(node);
  });
  assert.equal(overviewQuicks.length,0,
    "Overview no longer duplicates Charger-first assignment");
  assert.ok(find(card.shadowRoot,"button","Assign charger"),
    "Unassigned asset offers assignment directly on Overview");
  // Preserve the independent native Charger-side workflow.
  card._tab="Chargers";card._open="";card.render();
  assert.equal(card._editingField,"charger:drive:asset","Do not close a pending native selection as if confirmed");
  card.hass={...card._hass,states:{...card._hass.states,"select.drive_vehicle":{state:"none",attributes:{options:["none","Family car"],asset_ids_by_option:{none:null,"Family car":"car"}}}}};
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(card._editingField,"","Actual native readback closes the assignment editor");
  assignmentEdit().click();
  const nativeQuick=[];
  visit(card.shadowRoot,node=>{
    if(node.tag==="select"&&node.attributes?.["data-quick-assignment"]==="drive")nativeQuick.push(node);
  });
  nativeQuick[0].value="Family car";saveNativeDraft(card,nativeQuick[0],nativeCalls);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(fixture.configuration.chargers[0].asset,"car",
    "Native Charger selection persists in the canonical object");
  card.hass={...card._hass,states:{...card._hass.states,"select.drive_vehicle":{state:"Family car",attributes:{options:["none","Family car"],asset_ids_by_option:{none:null,"Family car":"different-car"}}}}};
  assert.equal(card._settingsFeedback.status,"accepted_unconfirmed","A matching label with a different stable ID cannot confirm assignment");
  card.hass={...card._hass,states:{...card._hass.states,"select.drive_vehicle":{state:"Family car",attributes:{options:["none","Family car"]}}}};
  assert.equal(card._settingsFeedback.status,"accepted_unconfirmed","Missing identity evidence cannot confirm assignment");
  card.hass={...card._hass,states:{...card._hass.states,"select.drive_vehicle":{state:"Family car",attributes:{options:["none","Family car"],asset_ids_by_option:{none:null,"Family car":"car"}}}}};
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(card._settingsFeedback.status,"confirmed","Matching native ID confirms assignment");
  card._tab="Chargers";card._open="";card.render();
  (find(card.shadowRoot,"summary","Asset settings")||find(card.shadowRoot,"summary","Charger settings")||find(card.shadowRoot,"button","Details")).click();
  fixture.configuration_revision="charger-color-before";
  card._data.configuration_revision="charger-color-before";
  card.render();
  const chargerSettings=ownerDraft(card.shadowRoot,"charger:drive");
  const chargerColor=find(ownerDraftField(chargerSettings,"charger:drive:plan_color"),"select");
  assert.ok(chargerColor,"charger owns its configurable plan color");
  assert.ok(content(card.shadowRoot).includes("Selected vehicle"),
    "Charger shows its selected vehicle on its own detail view");
  const previousWS=card._hass.callWS;
  const previousRevision=card._data.configuration_revision;
  const colorWrites=[];
  card._hass.callWS=async req=>{
    if(req.type==="robotix_multicharge/update_settings"){
      colorWrites.push(req);fixture.configuration.chargers[0].plan_color=req.changes.plan_color;
      fixture.configuration_revision="charger-color-confirmed";
      return {status:"accepted_unconfirmed",expected_revision:"charger-color-confirmed"};
    }
    return previousWS(req);
  };
  chargerColor.value="pink";chargerColor.events.change();
  assert.equal(colorWrites.length,0);
  find(chargerSettings,"button","Save").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(colorWrites.length,1);
  assert.deepEqual(colorWrites[0].changes,{plan_color:"pink"});
  assert.equal(colorWrites[0].scope,"charger");
  assert.equal(colorWrites[0].expected_revision,previousRevision);
  assert.equal(card._settingsFeedback.status,"confirmed");
  card._hass.callWS=previousWS;
  card._hass.language="nl";card.render();
  assert.ok(content(card.shadowRoot).includes("Laadpalen"),"Dutch card labels");
  card._hass.language="fr";card.render();
  assert.ok(content(card.shadowRoot).includes("Bornes"),"French card labels");
  for(const [lang,label] of [
    ["da","Ladere"],["nb","Ladere"],["sv","Laddare"],
    ["de","Ladepunkte"],["es","Puntos de carga"]
  ]){
    card._hass.language=lang;card.render();
    assert.ok(content(card.shadowRoot).includes(label),
      lang+" must translate the Charger view");
  }
  card._tab="Chargeable Assets";
  for(const [lang,power] of [
    ["de","Effektive Ladeleistung"],["es","Potencia efectiva de carga"]
  ]){
    card._hass.language=lang;card.render();
    assert.ok(content(card.shadowRoot).includes(power),
      lang+" must show the Asset-owned power sensor label");
  }
  card._tab="Chargers";
  card._hass.language="en";card.render();
  fixture.preference_entities.chargers.drive.confirm_connection="button.drive_confirm";
  fixture.connection_identity={drive:null};
  card.render();
  assert.ok(!find(card.shadowRoot,"button","Confirm connected vehicle"),
    "Normal resident surfaces must never require an extra confirmation");
  fixture.connection_identity={drive:{asset_id:"car",basis:"user_assignment"}};
  const statusEvse=fixture.configuration.chargers[0], statusVehicle=fixture.configuration.assets[0];
  const originalStates=fixture.charger_states;
  const originalPower=fixture.observations.chargers.drive.power_kw;
  const originalAssetPower=fixture.observations.assets.car.effective_power_kw;
  fixture.charger_states={drive:{activation:"active",charging_session:"charging",charging_state:"ready",operational_status:{status:"charging"},asset_operational_status:{status:"charging"}}};
  fixture.observations.chargers.drive.power_kw={quality:"ok",value:1.5};
  fixture.observations.assets.car.effective_power_kw={quality:"ok",value:1.5};
  assert.equal(card.operationalIndicator(statusEvse,statusVehicle).getAttribute("data-operational-status"),"charging");
  assert.equal(card.operationalIndicator(statusEvse).getAttribute("data-operational-status"),"charging");
  fixture.charger_states.drive.charging_state="error";
  fixture.charger_states.drive.operational_status=fixture.charger_states.drive.asset_operational_status={status:"problem",reason:"CHARGER_REPORTED_FAULT"};
  assert.equal(card.operationalIndicator(statusEvse).getAttribute("data-operational-status"),"problem");
  assert.equal(card.operationalIndicator(statusEvse,statusVehicle).getAttribute("data-operational-status"),"problem");
  fixture.charger_states.drive.charging_state="ready";
  fixture.charger_states.drive.charging_session="stopped";
  fixture.charger_states.drive.operational_status=fixture.charger_states.drive.asset_operational_status={status:"idle"};
  fixture.observations.chargers.drive.power_kw={quality:"ok",value:0};
  fixture.observations.assets.car.effective_power_kw={quality:"ok",value:0};
  assert.equal(card.operationalIndicator(statusEvse).getAttribute("data-operational-status"),"idle");
  assert.equal(card.operationalIndicator(statusEvse,statusVehicle).getAttribute("data-operational-status"),"idle");
  fixture.charger_states=originalStates;
  fixture.observations.chargers.drive.power_kw=originalPower;
  fixture.observations.assets.car.effective_power_kw=originalAssetPower;
  for(const tab of ["Overview","Chargeable Assets","Chargers"]){
    card._tab=tab;card.render();
    assert.ok(!find(card.shadowRoot,"button","Confirm connected vehicle"),
      "Ordinary assignment must not require repeated action on "+tab);
    assert.ok(!content(card.shadowRoot).includes("Use fixed assignment"));
  }
  fixture.connection_identity={drive:null};
  fixture.observations.chargers.drive.connected={quality:"ok",value:false};
  card._tab="Chargers";card.render();
  assert.ok(!find(card.shadowRoot,"button","Confirm connected vehicle"),
    "Disconnected charger must not ask for confirmation");
  fixture.observations.chargers.drive.connected={quality:"ok",value:true};
  card.render();
  const blockedStart=find(card.shadowRoot,"button","Start charging");
  assert.ok(blockedStart,"Uncommissioned hardware exposes preparation, not an optimistic physical action");
  assert.ok(blockedStart.disabled,"No backend default admission means direct Start is disabled");
  fixture.command_capabilities={drive:{
    resident_start_allowed:true,resident_default_kind:"goal",
    resident_default_reason:"SOC_SOURCE_UNAVAILABLE",resident_duration_default_minutes:30,
    resident_goal_reasons:{goal:"SOC_SOURCE_UNAVAILABLE",duration:"READY"},
    auto_allowed:true,stop_allowed:true,control_mode:"Stopped"
  }};
  card.render();
  const alternative=find(card.shadowRoot,"button","Charging options");
  assert.ok(alternative&&!alternative.disabled);
  assert.equal(alternative.getAttribute("data-primary-action"),"false");
  assert.ok(!find(card.shadowRoot,"button","Start charging").disabled);
  assert.equal(find(card.shadowRoot,"button","Start charging").getAttribute("data-primary-action"),"true");
  assert.equal(find(card.shadowRoot,"button","Auto").getAttribute("data-primary-action"),"false");
  const commandsBeforeAlternative=commands.length;
  find(card.shadowRoot,"button","Start charging").click();
  assert.ok(!find(card.shadowRoot,"button","Start manual charging").disabled);
  assert.equal(commands.length,commandsBeforeAlternative,"Opening an explicit alternative never sends a command");
  card._manualEditor="";
  delete card._manualDrafts.drive;
  card.render();

  fixture.command_capabilities={drive:{start_allowed:true,stop_allowed:true,reason:"READY",resident_start_allowed:true,resident_default_kind:"goal",resident_default_reason:"READY",resident_duration_default_minutes:30,resident_goal_reasons:{goal:"READY"},control_mode:"Automatic",auto_allowed:true}};
  const previousAssetObservation=fixture.observations.assets.car.effective_power_kw;
  fixture.observations.assets.car.effective_power_kw={quality:"unknown",value:null};
  fixture.observations.chargers.drive.power_kw={quality:"ok",value:0};
  for(const tab of ["Overview","Chargeable Assets"]){
    card._tab=tab;card.render();
    const read=content(card.shadowRoot);
    assert.ok(read.includes("Actual charger power")&&read.includes("0.00 kW"),
      "Known charger zero is visible even without attributed session power on "+tab);
  }
  fixture.observations.assets.car.effective_power_kw=previousAssetObservation;
  const beforeStopPower=fixture.observations.chargers.drive.power_kw;
  for(const power of [{quality:"ok",value:0},{quality:"unavailable",value:null}]){
    fixture.observations.chargers.drive.power_kw=power;
    card._tab="Overview";card.render();
    assert.ok(find(card.shadowRoot,"button","Stop charging")&&!find(card.shadowRoot,"button","Stop charging").disabled,"Backend STOP authority must remain enabled even without positive measured power");
  }
  fixture.observations.chargers.drive.power_kw=beforeStopPower;
  card._hass.callWS=async request=>{
    commands.push(request);
    if(request.type==="robotix_multicharge/command"){
      return {
        charger_id:request.charger_id,action:request.action,
        status:"confirmed",reason:"INDEPENDENT_POWER_READBACK",
        readback_at:new Date().toISOString(),measured_power_kw:request.action==="start"?1.6:0
      };
    }
    return fixture;
  };
  fixture.command_request_epoch="test-runtime-epoch";
  card._tab="Chargers";card._last=0;
  await card.load();
  assert.ok(find(card.shadowRoot,"button","Start charging"));
  card._hass.callService=async(domain,service,args)=>{
    residentNativeCalls.push({domain,service,...args});
    const id="ctx-"+residentNativeCalls.length;
    fixture.command_outcomes={drive:{charger_id:"drive",controller_id:fixture.controller_id,
      configuration_revision:fixture.configuration_revision,ha_context_id:id,status:"confirmed",reason:"INDEPENDENT_POWER_READBACK"}};
    return {context:{id}};
  };
  const beforeStart=residentNativeCalls.length;
  const beforeLegacy=commands.filter(c=>c.type==="robotix_multicharge/command").length;
  find(card.shadowRoot,"button","Start charging").click();
  assert.equal(residentNativeCalls.length,beforeStart+1,"One click dispatches one native Charger action");
  assert.deepEqual(residentNativeCalls.at(-1),{domain:"button",service:"press",entity_id:"button.registered_drive_start"});
  assert.equal(commands.filter(c=>c.type==="robotix_multicharge/command").length,beforeLegacy,"Ordinary action never invokes legacy command transport");
  assert.equal(find(card.shadowRoot,"button","Start manual charging"),undefined,"Direct Start requires no second confirmation");
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(card._commandFeedback.drive.status,"confirmed","Native service completed after verified outcome");
  assert.ok(content(card.shadowRoot).includes("Charging"),
            "display only a returned physical confirmation");
  assert.ok(find(card.shadowRoot,"button","Stop charging"),
            "physically admitted Stop action is present");
  find(card.shadowRoot,"button","Stop charging").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(residentNativeCalls.at(-1),{domain:"button",service:"press",entity_id:"button.registered_drive_stop"});
  assert.equal(commands.filter(c=>c.type==="robotix_multicharge/command").length,beforeLegacy);
  const oldNativeStart=fixture.preference_entities.chargers.drive.start;
  delete fixture.preference_entities.chargers.drive.start;
  card.render();
  assert.equal(find(card.shadowRoot,"button","Start charging").disabled,true);
  await card.command("drive","manual_start");
  assert.equal(residentNativeCalls.length,beforeStart+2,"Missing native action must not dispatch");
  assert.equal(commands.filter(c=>c.type==="robotix_multicharge/command").length,beforeLegacy,"Missing native action must not fall back");
  fixture.preference_entities.chargers.drive.start=oldNativeStart;
  card.render();
  const staleRequests=[];
  card._hass.callWS=async req=>{
    staleRequests.push(req);
    if(req.type==="call_service"&&req.service==="charging_action"){
      fixture.command_request_epoch="new-runtime-epoch";
      throw Error("REQUEST_EPOCH_EXPIRED: refresh before a new explicit command");
    }
    return fixture;
  };
  fixture.configuration_revision=fixture.configuration_revision||"source-fixture-revision";
  card._data.configuration_revision=fixture.configuration_revision;
  await card.command("drive","manual_start",{duration_minutes:30});
  assert.equal(staleRequests.filter(req=>req.type==="call_service"&&req.service==="charging_action").length,1,"Expired identity never automatically replays");
  assert.ok(staleRequests.some(req=>req.type==="robotix_multicharge/get_plan"));
  assert.equal(card._data.command_request_epoch,"new-runtime-epoch");
  // UC14/21/22: a dirty owner form must not suppress native live
  // evidence or an independent authorized STOP; no fake success on fault.
  const liveData=JSON.parse(JSON.stringify(fixture));
  liveData.configuration_revision="live-draft-1";
  liveData.configuration.chargers[0].control_owner="multicharge";
  liveData.configuration.chargers[0].asset="car";
  liveData.charger_states={drive:{activation:"active",connection_state:"asset_connected",charging_session:"charging",charging_state:"ready",operational_status:{status:"charging"},asset_operational_status:{status:"charging"}}};
  liveData.observations.chargers.drive.power_kw={quality:"ok",value:2.3};
  liveData.observations.assets.car.effective_power_kw={quality:"ok",value:2.3};
  liveData.command_capabilities={drive:{control_mode:"Manual",automation_enabled:true,resident_manual_active:true,stop_allowed:true,auto_allowed:true,resident_default_reason:"SWITCH_ALREADY_ON"}};
  liveData.command_outcomes={};
  liveData.active_sessions={drive:{asset_id:"car",started_at:"2026-11-30T01:00:00+01:00",actual_energy_kwh:0.5,elapsed_minutes:10}};
  const liveCard=new Card(),liveRequests=[];
  liveCard.setConfig({});
  let finishStop;
  liveCard.hass={user:{is_admin:true},language:"en",states:{},
    callWS:async req=>{
      liveRequests.push(req);
      if(req.type==="robotix_multicharge/command")throw Error("Ordinary STOP must not use legacy transport");
      return liveData;
    },callService:(domain,service,args)=>{
      liveRequests.push({domain,service,...args});
      return new Promise(resolve=>{finishStop=resolve;});
    }};
  await new Promise(resolve=>setImmediate(resolve));
  liveCard._tab="Chargeable Assets";liveCard._open="asset:car";liveCard.render();
  const liveForm=ownerDraft(liveCard.shadowRoot,"asset:car");
  const liveName=find(ownerDraftField(liveForm,"asset:car:name"),"input");
  const beforeNodes=liveCard.shadowRoot.children;
  const liveStop=find(liveCard.shadowRoot,"button","Stop charging");
  const originalName=liveName.value;
  let draftActions;visit(liveForm,node=>{if(node.className==="dashboard-edit-actions owner-draft-actions")draftActions=node;});
  assert.equal(draftActions.hidden,true,"Clean owner form has no action clutter");
  liveName.value="Temporary change";liveName.events.change();
  assert.equal(draftActions.hidden,false);
  liveName.value=originalName;liveName.events.change();
  assert.equal(draftActions.hidden,true,"Reverted owner draft hides Save/Cancel again");
  assert.equal(liveCard.guardDraftNavigation(),true);
  liveName.value="Unsaved vehicle name";liveName.events.change();
  assert.ok(content(liveCard.shadowRoot).includes("Automatic enabled"));
  assert.ok(content(liveCard.shadowRoot).includes("Manual charging"));
  assert.ok(content(liveCard.shadowRoot).includes("2.30 kW"));
  liveData.active_sessions.drive.actual_energy_kwh=1.75;
  liveData.observations.chargers.drive.power_kw={quality:"ok",value:1.25};
  liveData.charger_states.drive.asset_operational_status={status:"problem",reason:"CHARGER_REPORTED_FAULT"};
  await liveCard.load();
  assert.equal(liveCard.shadowRoot.children,beforeNodes);
  assert.equal(liveName.value,"Unsaved vehicle name");
  assert.ok(content(liveCard.shadowRoot).includes("1.25 kW")&&content(liveCard.shadowRoot).includes("Problem"));
  assert.ok(content(liveCard.shadowRoot).includes("1.75 kWh"),"Live session metrics update while draft is preserved");
  assert.equal(liveStop.disabled,false);
  liveStop.click();
  assert.equal(liveRequests.filter(r=>r.type==="robotix_multicharge/command").length,0);
  assert.deepEqual(liveRequests.filter(r=>r.domain==="button"),[{domain:"button",service:"press",entity_id:"button.registered_drive_stop"}]);
  assert.ok(content(liveCard.shadowRoot).includes("Pending"));
  liveData.observations.chargers.drive.power_kw={quality:"ok",value:0};
  liveData.charger_states.drive.asset_operational_status={status:"ready",reason:"TARGET_MET"};
  liveData.charger_states.drive.operational_status={status:"idle"};
  liveData.command_capabilities.drive={control_mode:"Stopped",automation_enabled:false,resident_manual_active:false,stop_allowed:true,auto_allowed:true,resident_default_reason:"READY"};
  liveData.active_sessions={};
  liveData.command_outcomes={drive:{charger_id:"drive",controller_id:liveData.controller_id,
    configuration_revision:liveData.configuration_revision,ha_context_id:"native-draft-stop",status:"confirmed",reason:"STOP_CONFIRMED"}};
  finishStop({context:{id:"native-draft-stop"}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(liveCard.shadowRoot.children,beforeNodes,"Confirmed STOP must not replace owner editor");
  assert.equal(liveName.value,"Unsaved vehicle name");
  assert.ok(content(liveCard.shadowRoot).includes("0.00 kW")&&content(liveCard.shadowRoot).includes("Ready"));
  assert.ok(content(liveCard.shadowRoot).includes("Automatic paused"));
  let activeProgress=false;visit(liveCard.shadowRoot,node=>{if(node.getAttribute("data-active-session")==="drive")activeProgress=true;});
  assert.equal(activeProgress,false,"Confirmed STOP clears live progress during draft");
  assert.equal(liveCard.guardDraftNavigation(),false);
  liveData.configuration_revision="live-draft-2";
  liveData.configuration.chargers[0].asset=undefined;
  await liveCard.load();
  assert.equal(liveName.value,"Unsaved vehicle name","Concurrent structural revision retains draft for Cancel");
  assert.equal(liveStop.disabled,true,"Stale Asset assignment must not command another vehicle");
  assert.equal(find(liveCard.shadowRoot,"button","Start charging").disabled,true);
  assert.ok(content(liveForm).includes("Settings changed; refresh and retry"));
  const writesBefore=liveRequests.filter(r=>r.type==="robotix_multicharge/update_settings").length;
  find(liveForm,"button","Save").click();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(liveRequests.filter(r=>r.type==="robotix_multicharge/update_settings").length,writesBefore);
  find(liveForm,"button","Cancel").click();
  assert.equal(liveCard._ownerDraftDirty,null);

  // Compact unused assets retain visible Quick Status, goal and schedule,
  // while switching depth changes no configuration or physical state.
  liveData.configuration.chargers[0].asset=undefined;
  liveCard._tab="Chargeable Assets";liveCard._open="";liveCard._focusAsset="";
  liveCard._detailLevel="Basic";liveCard.render();
  let compactCard;
  visit(liveCard.shadowRoot,node=>{if(node.attributes["data-mc-object"]==="asset:car")compactCard=node;});
  assert.ok(compactCard.className.includes("compact-owner"));
  let financeFold,planningFold;
  visit(compactCard,node=>{
    if(node.attributes["data-disclosure"]==="asset:car:finance")financeFold=node;
    if(node.attributes["data-disclosure"]==="asset:car:planning")planningFold=node;
  });
  assert.ok(!financeFold&&!planningFold,"Quick Status is no longer hidden for unassigned assets");
  assert.ok(find(compactCard,"button","Set charging goal")&&find(compactCard,"button","Schedule charging"));
  assert.ok(find(compactCard,"button","Assign charger"));
  const statusIndex=compactCard.children.findIndex(node=>node.className==="financial-headline");
  const actionIndex=compactCard.children.findIndex(node=>node.className==="topic-quick");
  assert.ok(statusIndex>=0&&actionIndex>statusIndex,"Finance always precedes owner actions");
  assert.ok(find(compactCard.children[statusIndex],"button"));
  const beforeDepth=liveRequests.length;
  liveCard.setDetailLevel("Advanced");
  assert.equal(liveRequests.length,beforeDepth,"Presentation depth is not a configuration write");

  liveCard._tab="Overview";liveCard._open="";liveData.live={active_chargers:1,connected_chargers:null,charging_chargers:null,actual_power_kw:null};
  liveCard.render();
  let siteStatus;
  visit(liveCard.shadowRoot,node=>{if(node.className==="card charging-site-overview")siteStatus=node;});
  assert.ok(siteStatus,"Site status card exists");
  let brandHeading;
  visit(liveCard.shadowRoot,node=>{if(node.className==="heading-brand")brandHeading=node;});
  assert.ok(brandHeading&&brandHeading.children[0].tagName==="IMG","Brand precedes title");
  assert.equal(brandHeading.children[0].getAttribute("alt"),"Robotix.be");
  assert.equal(brandHeading.children[0].getAttribute("width"),"64");
  assert.equal(brandHeading.children[0].getAttribute("height"),"64");
  assert.ok(brandHeading.children[0].getAttribute("src").startsWith("/robotix_multicharge/frontend/brand/icon.png?v="));
  assert.ok(content(brandHeading.children[1]).includes("MultiCharge"));
  const siteOrder=siteStatus.children.map(node=>node.className);
  const primaryIndex=siteOrder.indexOf("grid site-metrics");
  const financeIndex=siteOrder.indexOf("grid site-finance");
  const countsIndex=siteOrder.indexOf("row site-counts");
  const actionsIndex=siteOrder.indexOf("site-actions");
  assert.ok(primaryIndex>=0&&financeIndex===primaryIndex+1&&countsIndex===financeIndex+1&&actionsIndex===countsIndex+1,"All four site status tiles precede charger counts and Quick Actions");
  assert.ok(content(liveCard.shadowRoot).includes("Connected chargers · Unknown"));
  assert.ok(content(liveCard.shadowRoot).includes("Charging now · Unknown"));
  liveData.live={active_chargers:1,connected_chargers:null,charging_chargers:null,actual_power_kw:null,observed_power_subtotal_kw:1.25,observed_power_chargers:1,configured_chargers:4};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("1.25 kW")&&content(liveCard.shadowRoot).includes("Partial coverage"));
  let partialPower;
  visit(liveCard.shadowRoot,node=>{if(node.attributes["data-observed-power"]==="")partialPower=node;});
  assert.ok(partialPower&&!partialPower.hidden&&partialPower.textContent==="Partial coverage");
  assert.ok(content(liveCard.shadowRoot).includes("Charging now · Unknown"));
  assert.ok(content(liveCard.shadowRoot).includes("Charging now · Unknown"),"Partial evidence does not replace strict aggregate");
  liveData.live={...liveData.live,observed_connected_chargers:1,observed_connection_chargers:2,observed_charging_chargers:0};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Connected chargers · 1 · Partial coverage"));
  assert.ok(content(liveCard.shadowRoot).includes("Charging now · 0 · Partial coverage"));
  let qualifiedCount=false;
  visit(liveCard.shadowRoot,node=>{if(node.getAttribute("title")==="Partial coverage · 1 / 4")qualifiedCount=true;});
  assert.ok(qualifiedCount,"Coverage denominator remains discoverable");
  liveData.live={...liveData.live,observed_power_subtotal_kw:0,observed_power_chargers:0};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Charging now · Unknown"),"No coverage is not an observed zero count");
  let hiddenPartialPower;
  visit(liveCard.shadowRoot,node=>{if(node.attributes["data-observed-power"]==="")hiddenPartialPower=node;});
  assert.ok(hiddenPartialPower?.hidden,"No coverage is not measured zero");
  liveData.live={active_chargers:1,connected_chargers:1,charging_chargers:1,actual_power_kw:1.75};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Connected chargers · 1"));
  assert.ok(content(liveCard.shadowRoot).includes("1.75 kW"),"Overview renders the authoritative Controller aggregate, not a sum of charger observations");
  // A continuation proposal is not the next resident action during measured draw.
  const nextNow=Date.now();
  liveData.configuration.chargers[0].asset="car";
  liveData.charger_states.drive.operational_status={status:"charging"};
  liveData.charger_states.drive.asset_operational_status={status:"charging"};
  liveData.goal_assessments={drive:{asset_id:"car",status:"planned",conditional:false,
    planned_finish_at:new Date(nextNow+3600000).toISOString()}};
  liveData.slots=[{charger_id:"drive",asset_id:"car",proposed_power_kw:1.75,
    start:new Date(nextNow+900000).toISOString(),end:new Date(nextNow+1800000).toISOString()}];
  liveData.status="proposed";
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Charging · "+liveData.configuration.assets[0].name+" · Planned finish"));
  assert.ok(!content(liveCard.shadowRoot).includes("Next planned session ·"),"Active draw takes precedence over a future quarter");
  liveData.charger_states.drive.operational_status={status:"idle"};
  liveData.charger_states.drive.asset_operational_status={status:"idle"};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Next planned session ·"),"A proposal alone does not establish charging");
  // A stale observation is not a measured zero or a generic offline state.
  liveData.observations.chargers.drive.power_kw={quality:"stale",value:null,reason:"SOURCE_STALE"};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Data not up to date"));
  liveData.observations.chargers.drive.power_kw={quality:"unavailable",value:null,reason:"SOURCE_UNAVAILABLE"};
  liveCard.render();
  assert.ok(content(liveCard.shadowRoot).includes("Unavailable"));
  // Approved compact goal presentation uses the selected planner cap and
  // one guarded Asset edit in each of the four existing owner views.
  const goalData=JSON.parse(JSON.stringify(fixture));
  goalData.configuration_revision="actionable-before";
  Object.assign(goalData.configuration.assets[0],{maximum_price_per_kwh:0.35,price_currency:"EUR",opportunistic_kind:"type2",opportunistic_level_pct:90});
  goalData.goal_assessments={drive:{asset_id:"car",status:"shortfall",reason:"PRICE_LIMIT_BLOCKED",
    configured_price_cap:0.35,effective_price_cap:0.27,price_currency:"EUR",planning_mode:"Automatic",
    required_grid_kwh:4,planned_grid_kwh:0.345,shortfall_grid_kwh:3.655,
    deadline:"2026-11-22T18:00:00+01:00",timeline_windows:[{start:"2026-11-22T12:00:00+01:00",end:"2026-11-22T12:15:00+01:00"}]}};
  goalData.price_slots=[{start:"2026-11-22T12:00:00+01:00",end:"2026-11-22T12:15:00+01:00",price_per_kwh:0.18,currency:"EUR",basis:"spot"}];
  const actionable=new Card(),goalWrites=[];
  actionable.hass={user:{is_admin:true},states:{},callWS:async req=>{
    if(req.type==="robotix_multicharge/update_settings"){
      goalWrites.push(req);Object.assign(goalData.configuration.assets[0],req.changes);
      goalData.configuration_revision="actionable-after";
      Object.assign(goalData.goal_assessments.drive,{status:"achievable",reason:"PROPOSED",effective_price_cap:0.45,configured_price_cap:0.50,planned_grid_kwh:4,shortfall_grid_kwh:0});
      return {status:"accepted_unconfirmed",expected_revision:goalData.configuration_revision};
    }
    return goalData;
  }};
  await new Promise(resolve=>setImmediate(resolve));
  const priceSummary=()=>{let found;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-disclosure")==="goal:car:drive")found=n;});return found;};
  for(const tab of ["Overview","Charging Plan","Chargeable Assets","Chargers"]){
    actionable._tab=tab;actionable.render();
    const fold=priceSummary();
    assert.ok(fold&&!fold.open,tab+" has the same default-closed goal explanation");
    assert.ok(content(fold.children[0]).includes("Goal not covered at max.")&&content(fold.children[0]).includes("0.27"),tab+" uses effective cap");
    assert.ok(content(fold).includes("0.35")&&content(fold).includes("0.27"));
    let outcome;visit(actionable.shadowRoot,n=>{if(n.children?.includes(fold))outcome=n;});
    for(const action of ["Set charging goal","Schedule charging"]){
      assert.ok(find(outcome,"button",action),tab+" daily action is on the shared card");
      assert.ok(!find(fold,"button",action),tab+" daily action is not hidden in the explanation");
    }
  }
  assert.equal(goalWrites.length,0);
  // All assigned views use the same presentation and owner actions when
  // a result is absent, belongs to another Asset, or returns after a refresh.
  const assessment=goalData.goal_assessments.drive;
  for(const tab of ["Overview","Charging Plan","Chargeable Assets","Chargers"]){
    actionable._tab=tab;
    for(const invalid of [undefined,{...assessment,asset_id:"different-asset"}]){
      goalData.goal_assessments.drive=invalid;actionable.render();
      const fold=priceSummary();
      assert.ok(content(fold.children[0]).includes("Cannot assess goal"),tab);
      let outcome;visit(actionable.shadowRoot,n=>{if(n.children?.includes(fold))outcome=n;});
      assert.equal(outcome.getAttribute("data-goal-status"),"unavailable");
      assert.ok(find(outcome,"button","Set charging goal"));
      assert.ok(find(outcome,"button","Schedule charging"));
      assert.ok(!find(fold,"button","Edit"),"No other Asset's price edit");
    }
    goalData.goal_assessments.drive=assessment;actionable.render();
    const fold=priceSummary();
    let outcome;visit(actionable.shadowRoot,n=>{if(n.children?.includes(fold))outcome=n;});
    // Simulate passive observation refresh while another owner draft is open.
    actionable._unsavedInput=true;
    delete goalData.goal_assessments.drive;actionable.passiveRender();
    assert.equal(priceSummary(),fold);assert.equal(outcome.getAttribute("data-goal-status"),"unavailable");
    assert.ok(!outcome.hidden&&find(outcome,"button","Set charging goal"));
    assert.ok(content(fold.children[0]).includes("Cannot assess goal"));
    goalData.goal_assessments.drive=assessment;actionable.passiveRender();
    assert.equal(outcome.getAttribute("data-goal-status"),"shortfall");
    assert.ok(content(fold.children[0]).includes("0.27"));
    actionable._unsavedInput=false;
  }
  actionable._tab="Charging Plan";actionable._filter="asset:car";actionable.render();
  const selectedChart=()=>{
    let chart;
    visit(actionable.shadowRoot,n=>{
      if(!n._mcSignature)return;
      const options=JSON.parse(n._mcSignature);
      if(options.chart.id==="MultiCharge combined power and price")chart=options;
    });
    return chart;
  };
  const annotations=selectedChart();
  assert.equal(annotations.annotations.yaxis[0].y,0.27);
  assert.equal(annotations.annotations.yaxis[0].yAxisIndex,annotations.yaxis.length-1);
  assert.ok(annotations.annotations.xaxis.some(mark=>mark.x===Date.parse(assessment.deadline)));
  const deadline=assessment.deadline;
  assessment.price_currency="USD";assessment.deadline="2027-01-01T06:00:00+01:00";
  actionable.render();
  assert.equal(selectedChart().annotations.yaxis?.length??0,0,"Different currency never shares the price axis");
  assert.ok(!selectedChart().annotations.xaxis.some(mark=>mark.x===Date.parse(assessment.deadline)),"Out-of-range deadline stays off the chart");
  assessment.price_currency="EUR";assessment.deadline=deadline;actionable.render();
  const planSelect=kind=>{let select;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-mc-view-select")===kind)select=n;});return select;};
  const rangeSelect=planSelect("range");
  actionable.shadowRoot.activeElement=rangeSelect;
  rangeSelect.value="charger:drive";
  actionable.shadowRoot.events.input({target:rangeSelect});
  assert.equal(actionable.editingInProgress(),false,"Focused plan filter is navigation, not a settings draft");
  rangeSelect.events.change();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(actionable._queryScope,"charger:drive");
  assert.notEqual(planSelect("range"),rangeSelect,"Filtered query repaints the actual view");
  // Select controls do not generate a click on the protected editor buttons.
  // Both view selectors must still honor the existing dirty-owner guard.
  let priceEdit;visit(priceSummary(),n=>{if(n.getAttribute("aria-label")==="Edit Maximum price per kWh")priceEdit=n;});
  priceEdit.click();
  let planEditor;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-edit-field")==="asset:car:maximum_price_per_kwh")planEditor=n;});
  const dirtyPrice=find(planEditor,"input");
  dirtyPrice.value="0.50";dirtyPrice.events.input();
  const dirtyRange=planSelect("range"),dirtyPerspective=planSelect("perspective"),previousPerspective=dirtyPerspective.value;
  dirtyRange.value="asset:car";dirtyRange.events.change();
  dirtyPerspective.value=previousPerspective==="vehicle"?"charger":"vehicle";dirtyPerspective.events.change();
  assert.equal(actionable._filter,"charger:drive");assert.equal(dirtyRange.value,"charger:drive");
  assert.equal(dirtyPerspective.value,previousPerspective);
  assert.equal(find(planEditor,"input").value,"0.50");assert.equal(goalWrites.length,0);
  find(planEditor,"button","Cancel").click();
  actionable.shadowRoot.activeElement=null;
  actionable._tab="Overview";actionable._filter="";actionable.render();
  const editCap=()=>{let found;visit(priceSummary(),n=>{if(n.getAttribute("aria-label")==="Edit Maximum price per kWh")found=n;});found.click();};
  editCap();
  let editPanel;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-edit-field")==="asset:car:maximum_price_per_kwh")editPanel=n;});
  assert.ok(editPanel&&priceSummary().open);
  const input=find(editPanel,"input");input.value="0.50";
  find(editPanel,"button","Cancel").click();
  assert.equal(goalWrites.length,0);
  editCap();editPanel=null;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-edit-field")==="asset:car:maximum_price_per_kwh")editPanel=n;});
  const priceInput=find(editPanel,"input");priceInput.value="0.50";
  goalData.configuration_revision="concurrent-change";
  actionable._data.configuration_revision="concurrent-change";
  find(editPanel,"button","Save").click();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(goalWrites.length,0);assert.equal(priceInput.value,"0.50");
  actionable._data.configuration_revision="actionable-before";goalData.configuration_revision="actionable-before";
  find(editPanel,"button","Save").click();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(goalWrites.length,1);assert.deepEqual(goalWrites[0].changes,{maximum_price_per_kwh:0.5});
  assert.equal(goalWrites[0].target_id,"car");
  assert.ok(content(priceSummary()).includes("Goal achievable by deadline"));
  // The shared goal outcome must be translated, not just the six tab labels.
  for(const [language,headline] of Object.entries({"nl":"Doel haalbaar vóór de deadline","fr":"Objectif réalisable avant l’échéance","da":"Mål kan nås inden fristen","nb":"Målet kan nås innen fristen","sv":"Målet kan nås före tidsgränsen","de":"Ziel bis zur Frist erreichbar","es":"Objetivo alcanzable antes del plazo"})){
    actionable._hass.language=language;actionable.render();
    assert.ok(content(priceSummary().children[0]).includes(headline),language+" shared goal outcome");
  }
  actionable._hass.language="en";actionable.render();

  // Every materialized native disclosure remains inside the agreed depth.
  const maxDepth=(node,depth=0)=>{const here=depth+(node.tagName==="DETAILS"?1:0);return Math.max(here,...(node.children||[]).map(child=>maxDepth(child,here)));};
  for(const tab of ["Overview","Charging Plan","Chargeable Assets","Chargers","Finance & Consumption","Settings"]){
    actionable._tab=tab;actionable._open=tab==="Chargeable Assets"?"asset:car":tab==="Chargers"?"charger:drive":"";
    for(const level of ["Basic","Advanced","Expert"]){actionable._detailLevel=level;actionable.render();assert.ok(maxDepth(actionable.shadowRoot)<=3,tab+" "+level+" maximum disclosure depth");}
  }
  // Read-only charger details distinguish native hardware, configured
  // preference and the actually usable electrical range without guessing.
  const electricalData=JSON.parse(JSON.stringify(goalData));
  Object.assign(electricalData.configuration.chargers[0],{kind:"variable_current",rated_power_kw:7.4,
    phase_count:1,voltage_v:230,min_current_a:6,max_current_a:16,current_step_a:1});
  electricalData.charger_setup={drive:{
    native_current:{min_current_a:6,max_current_a:32,current_step_a:1},
    configured_current:{min_current_a:6,max_current_a:16,current_step_a:1},
    effective_current:{min_current_a:6,max_current_a:15,current_step_a:1},
    operating_current:{min_current_a:6,max_current_a:12,current_step_a:1},
    effective_electrical:{phase_count:1,voltage_v:230,phase_ids:["L2"],circuit_id:"drive-circuit",circuit_limit_a:12},
    operating_power_kw:{min:1.38,max:2.76,step:0.23}}};
  const electricalCard=new Card();
  electricalCard.hass={user:{is_admin:false},states:{},callWS:async()=>electricalData};
  await new Promise(resolve=>setImmediate(resolve));
  electricalCard._tab="Chargers";electricalCard.render();
  let technical;visit(electricalCard.shadowRoot,node=>{if(node.getAttribute("data-disclosure")==="charger:drive:states")technical=node;});
  assert.ok(technical&&!technical.open);
  const evidence=content(technical);
  for(const value of ["Native device current range","6–32 A","Configured current range","6–16 A",
    "Effective current range","6–15 A","Operating current range","6–12 A","1.38–2.76 kW",
    "Connected phases","L2","Supply circuit","drive-circuit","Circuit breaker limit","12 A"])assert.ok(evidence.includes(value),value);
  assert.ok(!find(technical,"button","Change activation"));
  assert.ok(!find(technical,"button","Review charger setup"));
  electricalData.charger_setup.drive.effective_current={};
  electricalData.charger_setup.drive.operating_current=null;
  electricalData.charger_setup.drive.operating_power_kw=null;
  electricalCard.render();technical=null;visit(electricalCard.shadowRoot,node=>{if(node.getAttribute("data-disclosure")==="charger:drive:states")technical=node;});
  assert.ok(content(technical).includes("Unknown")&&!content(technical).includes("6–15 A")&&!content(technical).includes("6–12 A"));
  electricalCard.disconnectedCallback();
  // Show the backend's selected-range energy independently of tariff coverage.
  // The missing-asset recovery route opens the existing native Charger editor.
  goalData.view_planned_cost={energy_kwh:4,cost:null,currency:null,basis:null,quality:"incomplete_tariff"};
  goalData.view_indicative_cost={energy_kwh:2,cost:0.4,currency:"EUR",basis:"spot",quality:"qualified_plan_estimate"};
  const assigned=goalData.configuration.chargers[0].asset;
  delete goalData.configuration.chargers[0].asset;
  actionable._tab="Charging Plan";actionable._filter="";actionable.render();
  const planText=content(actionable.shadowRoot);
  assert.ok(planText.includes("Planned charging cost")&&planText.includes("4.00 kWh · Unknown"));
  assert.ok(planText.includes("Indicative charging cost")&&planText.includes("2.00 kWh")&&planText.includes("Spot price"));
  let assignment;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-plan-assignment")==="drive")assignment=n;});
  assert.ok(assignment,"Unassigned Charger has a contextual recovery action");
  const assignmentWritesBefore=goalWrites.length;
  assignment.click();
  assert.equal(actionable._tab,"Chargers");
  assert.equal(actionable._editingField,"charger:drive:asset");
  let nativeSelect;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-quick-assignment")==="drive")nativeSelect=n;});
  assert.ok(nativeSelect,"Recovery reuses the native assignment control");
  assert.equal(goalWrites.length,assignmentWritesBefore);
  actionable._editingField="";
  goalData.configuration.chargers[0].asset=assigned;
  delete goalData.view_planned_cost;delete goalData.view_indicative_cost;
  actionable.render();
  // Display preferences remain in the one typed controller form, while
  // the saved price/priority/opportunity summary is meaningful when closed.
  actionable._tab="Settings";actionable.setDetailLevel("Basic");
  assert.equal(actionable._detailLevel,"Basic");
  const controller=ownerDraft(actionable.shadowRoot,"controller:site");
  let preferences;visit(controller,node=>{if(node.getAttribute("data-owner-group")==="controller:site:Dashboard preferences")preferences=node;});
  assert.ok(preferences&&ownerDraftField(preferences,"controller:site:plan_label_mode"));
  assert.ok(ownerDraftField(preferences,"controller:site:show_indicative_forecast"));
  // Existing integration diagnostics must show qualified native values,
  // rather than fabricating a zero for missing forecast intervals or null kW.
  Object.assign(goalData.observations.sources,{tariff_slot_count:null,tariff_basis:"spot",
    available_solar_kw:{quality:"OK",value:null},
    current_export_price:{quality:"ok",value:-0.07,currency:"EUR"},
    grid_power:{quality:"stale",value:2,reason:"SOURCE_STALE"}});
  actionable.render();
  const integrations=()=>{let section;visit(actionable.shadowRoot,n=>{if(n.getAttribute("data-disclosure")==="controller:integrations")section=n;});return section;};
  assert.ok(content(integrations()).includes("Spot price"));
  assert.ok(content(integrations()).includes("-")&&content(integrations()).includes("0.07")&&content(integrations()).includes("/kWh"));
  assert.ok(content(integrations()).includes("Data not up to date"));
  assert.ok(!content(integrations()).includes("null kW")&&!content(integrations()).includes("2 kW"));
  const valueOf=(section,label)=>{let value;visit(section,n=>{if(n.className==="pair"&&content(n.children[0]).includes(label))value=content(n.children[1]).trim();});return value;};
  assert.equal(valueOf(integrations(),"Forecast intervals"),"Unknown");
  goalData.observations.sources.tariff_slot_count=0;actionable.render();
  assert.equal(valueOf(integrations(),"Forecast intervals"),"0");
  assert.equal(valueOf(integrations(),"Available surplus"),"Unknown");
  Object.assign(goalData.configuration.assets[0],{priority:4,minimum_soc_pct:20,low_soc_trigger_pct:25,
    low_price_trigger_per_kwh:0.03,continuous_charging:false,maintain_soc_until_ready_by:true});
  actionable._tab="Chargeable Assets";actionable._open="asset:car";actionable.render();
  let decisions;visit(actionable.shadowRoot,node=>{if(node.getAttribute("data-owner-group")==="asset:car:Price & charging decisions")decisions=node;});
  assert.ok(decisions,"Price & charging decisions group exists");
  assert.equal(decisions.open,false,"Basic mode closes the owner group");
  assert.ok(content(decisions.children[0]).includes("0.50"),content(decisions.children[0]));
  assert.ok(content(decisions.children[0]).includes("type2"),content(decisions.children[0]));
  for(const label of ["Vehicle charging priority 4","Minimum battery priority 20%","Early low-battery trigger 25%",
    "Immediate low-price trigger","0.03","Require continuous charging: No","Maintain SoC until Ready By: Yes"])
    assert.ok(content(decisions.children[0]).includes(label),label+" in the closed preferences summary");
  const assetWritesBefore=goalWrites.length;
  const readonly=new Card();
  readonly.hass={user:{is_admin:false},states:{},callWS:async()=>goalData};
  await new Promise(resolve=>setImmediate(resolve));
  readonly._tab="Chargeable Assets";readonly._open="asset:car";readonly.render();
  let readonlyDecisions;visit(readonly.shadowRoot,n=>{if(n.getAttribute("data-owner-group")==="asset:car:Price & charging decisions")readonlyDecisions=n;});
  assert.equal(content(readonlyDecisions.children[0]),content(decisions.children[0]));
  assert.ok(!find(readonlyDecisions,"input")&&!find(readonlyDecisions,"button","Save"));
  assert.equal(goalWrites.length,assetWritesBefore);readonly.disconnectedCallback();
  // Financial qualification is visible before the data-quality fold opens.
  actionable._data.period_costs={controller:{site:{today:{observed_energy_kwh:2,observed_seconds:60,
    expected_seconds:120,cost:null,covered_cost:-0.15,covered_energy_kwh:1,currency:"EUR",
    basis:"variable_reference",average_price_per_kwh:-0.15}}}};
  actionable._financeView={period:"today",group:"total",owner:""};
  actionable._tab="Finance & Consumption";actionable.render();
  let financeTotals,quality;visit(actionable.shadowRoot,node=>{
    if(node.className==="grid finance-totals")financeTotals=node;
    if(node.getAttribute("data-disclosure")==="finance:coverage")quality=node;
  });
  assert.ok(financeTotals&&content(financeTotals).includes("Variable reference price")&&
    content(financeTotals).includes("Partial coverage")&&content(financeTotals).includes("2.00 kWh")&&
    content(financeTotals).includes("1.00 kWh"));
  assert.ok(quality&&!quality.open&&content(quality.children[0]).includes("Data quality"));
  actionable.disconnectedCallback();
  console.log("MultiCharge source-only six-view and native-command wiring PASS (not HA browser acceptance)");
}
main().catch(error=>{console.error(error);process.exitCode=1;});
