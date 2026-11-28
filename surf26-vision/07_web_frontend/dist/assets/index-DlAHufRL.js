(function(){const e=document.createElement("link").relList;if(e&&e.supports&&e.supports("modulepreload"))return;for(const i of document.querySelectorAll('link[rel="modulepreload"]'))a(i);new MutationObserver(i=>{for(const l of i)if(l.type==="childList")for(const u of l.addedNodes)u.tagName==="LINK"&&u.rel==="modulepreload"&&a(u)}).observe(document,{childList:!0,subtree:!0});function n(i){const l={};return i.integrity&&(l.integrity=i.integrity),i.referrerPolicy&&(l.referrerPolicy=i.referrerPolicy),i.crossOrigin==="use-credentials"?l.credentials="include":i.crossOrigin==="anonymous"?l.credentials="omit":l.credentials="same-origin",l}function a(i){if(i.ep)return;i.ep=!0;const l=n(i);fetch(i.href,l)}})();const nt="http://127.0.0.1:8000",$=Object.freeze([1,2,3,4]);class L extends Error{constructor(e,{status:n=0,type:a="NetworkError"}={}){super(e),this.name="ApiError",this.status=n,this.type=a}}function at(t=nt,e=globalThis.fetch){const n=t.replace(/\/$/,"");async function a(i,{method:l="GET",body:u}={}){let m;try{m=await e(`${n}${i}`,{method:l,headers:u===void 0?void 0:{"Content-Type":"application/json"},body:u===void 0?void 0:JSON.stringify(u)})}catch(G){throw new L(G instanceof Error?G.message:"Unable to reach the Robot API.")}const y=await it(m);if(!m.ok)throw new L(y?.error?.message??y?.detail??`Request failed with HTTP ${m.status}.`,{status:m.status,type:y?.error?.type??"HttpError"});return y}return{getStatus:()=>a("/api/status"),startup:()=>a("/api/startup",{method:"POST"}),stop:()=>a("/api/stop",{method:"POST"}),setSuction:i=>a("/api/suction",{method:"POST",body:{action:i}}),getAxisState:i=>a(`/api/axes/${encodeURIComponent(i)}`),getCurrentTcpPose:()=>a("/api/motion/base/current"),planBaseTarget:i=>a("/api/motion/base/plan",{method:"POST",body:i}),executeBaseTarget:i=>a("/api/motion/base/execute",{method:"POST",body:i}),moveToScanPosition:i=>a(`/api/scan-positions/${encodeURIComponent(i)}/move`,{method:"POST"}),pickOneAtScanPosition:i=>a(`/api/scan-positions/${encodeURIComponent(i)}/pick-one`,{method:"POST"}),scanAndPick:()=>a("/api/scan-pick",{method:"POST"}),returnToStartup:()=>a("/api/motion/return-to-startup",{method:"POST"}),moveAxisRelative:(i,l)=>a(`/api/axes/${encodeURIComponent(i)}/move-relative`,{method:"POST",body:{delta:l}})}}async function it(t){const e=await t.text();if(!e)return null;try{return JSON.parse(e)}catch{if(!t.ok)return null;throw new L("Robot API returned an invalid JSON response.",{status:t.status,type:"InvalidResponse"})}}const ot="http://127.0.0.1:8000",g=at(ot);function ct(t,e,n){const a=t.startup||t.stop||t.returnToStartup||t.tcpPlan||t.tcpExecute||t.scanPick||t.jog||t.suction,i=String(e??"").toLowerCase(),l=String(n??"").toLowerCase(),u=i==="ready";return{startup:!a&&["created","shutdown"].includes(i),returnToStartup:!a&&u&&l==="execute",tcpPlan:!a&&u,tcpExecute:!a&&u,jog:!a&&u,suction:!a&&u&&l==="execute",stop:!t.stop}}function H(t,e){const n=String(t??"").toLowerCase(),a=e.startup||e.stop||e.returnToStartup||e.tcpPlan||e.tcpExecute||e.scanPick||e.jog||e.suction;return["ready","disabled"].includes(n)&&!a}function J(t,e){const n=String(t??"").toLowerCase(),a=e.startup||e.stop||e.returnToStartup||e.tcpPlan||e.tcpExecute||e.scanPick||e.jog||e.suction;return n==="ready"&&!a}const q=[{id:"slide",label:"Slide",unit:"mm"},{id:"z",label:"Z Axis",unit:"mm"},{id:"shoulder",label:"Shoulder",unit:"deg"},{id:"elbow",label:"Elbow",unit:"deg"},{id:"rotation",label:"Rotation",unit:"deg"}],C="http://127.0.0.1:9100".replace(/\/$/,""),o={startup:!1,stop:!1,returnToStartup:!1,tcpPlan:!1,tcpExecute:!1,scanPick:!1,jog:!1,suction:!1};let _=null,k=0,P=q[0],f=null,S=!1,v=null,d=null,T=null,E=!1,O=!1,B=!1,N=!1,M=0;document.querySelector("#app").innerHTML=`
  <div class="console-shell">
    <header class="topbar">
      <div class="brand-block">
        <div class="brand-mark" aria-hidden="true">
          <span></span><span></span><span></span>
        </div>
        <div>
          <p class="eyebrow">MUSHROOM PICKING PLATFORM</p>
          <h1>Robot Control</h1>
        </div>
      </div>

      <div class="status-cluster" aria-live="polite">
        <div class="status-readout">
          <span class="status-light is-offline" id="status-light"></span>
          <div>
            <span class="readout-label">Robot state</span>
            <strong id="robot-state">CONNECTING</strong>
          </div>
        </div>
        <div class="status-readout mode-readout">
          <span class="readout-label">Mode</span>
          <strong id="robot-mode">—</strong>
        </div>
        <div class="connection-copy" id="connection-copy">API connecting…</div>
      </div>

      <div class="topbar-actions">
        <button class="button button-secondary" id="startup-button" type="button">
          <span class="button-icon" aria-hidden="true">↗</span>
          <span id="startup-label">Startup</span>
        </button>
        <button class="button button-secondary return-button" id="return-button" type="button">
          <span class="button-icon" aria-hidden="true">↩</span>
          Return
        </button>
        <button class="stop-button" id="stop-button" type="button">
          <span class="stop-symbol" aria-hidden="true"></span>
          <span><small>MOTION</small>STOP</span>
        </button>
      </div>
    </header>

    <main class="workspace">
      <section class="card tcp-card" aria-labelledby="tcp-heading">
        <div class="card-heading">
          <div>
            <p class="section-index">01 / CARTESIAN TARGET</p>
            <h2 id="tcp-heading">TCP Absolute Position</h2>
            <p class="card-subtitle">Base Frame · Tool Center Point</p>
          </div>
          <span class="operation-chip is-idle" id="tcp-chip">IDLE</span>
        </div>

        <div class="current-tcp" id="current-tcp">
          <div class="current-tcp-heading">
            <div>
              <span class="axis-overline">CURRENT TCP</span>
              <strong>Base Frame</strong>
            </div>
            <span class="tcp-pose-health" id="tcp-pose-health">Awaiting pose</span>
          </div>
          <div class="current-tcp-grid">
            ${R("x","X","mm")}
            ${R("y","Y","mm")}
            ${R("z","Z","mm")}
            ${R("yaw","Yaw","deg")}
          </div>
        </div>

        <div class="preset-control-panel">
          <div class="scan-position-selector">
            <div class="scan-position-heading">
              <div>
                <span class="axis-overline">PRESET SCAN TARGET</span>
                <strong>Scan Positions</strong>
              </div>
              <span class="scan-selection" id="scan-selection">TCP target selected</span>
            </div>
            <div class="scan-position-grid" id="scan-position-grid" role="group" aria-label="Preset scan positions">
              ${$.map(t=>`
                  <button
                    class="scan-position-button"
                    type="button"
                    data-scan-position="${t}"
                    aria-pressed="false"
                  >
                    <small>POSITION</small>
                    <strong>${t}</strong>
                  </button>
                `).join("")}
            </div>
            <p class="scan-position-help">
              Select a preset, then move to it. Pick One handles one target; Pick All repeats at the selected position. Pick All Positions traverses all four areas.
            </p>
          </div>
          <div class="action-row scan-action-row">
            <button class="button button-primary button-large" id="scan-execute-button" type="button">
              <span class="button-kicker">MOVE TO PRESET</span>
              <span id="scan-execute-label">Select Position</span>
            </button>
            <button class="button button-secondary button-large" id="pick-one-button" type="button">
              <span class="button-kicker">CURRENT POSITION</span>
              <span id="pick-one-label">Select Position First</span>
            </button>
            <button class="button button-harvest button-large" id="pick-all-button" type="button">
              <span class="button-kicker">CURRENT POSITION</span>
              <span id="pick-all-label">Select Position First</span>
            </button>
            <button class="button button-scan-all button-large" id="scan-all-positions-button" type="button">
              <span class="button-kicker">ALL FOUR POSITIONS</span>
              <span id="scan-all-positions-label">Pick All Positions</span>
            </button>
          </div>
        </div>

        <div class="plan-panel is-empty" id="plan-panel">
          <div class="plan-empty">
            <span class="plan-empty-icon" aria-hidden="true">⌁</span>
            <div>
              <strong>No active plan</strong>
              <p>Enter a Base-frame target and run Plan to inspect the result.</p>
            </div>
          </div>
        </div>
      </section>

      <section class="card jog-card" aria-labelledby="jog-heading">
        <div class="card-heading">
          <div>
            <p class="section-index">02 / MANUAL AXIS</p>
            <h2 id="jog-heading">Single Axis Jog</h2>
            <p class="card-subtitle">Relative movement · Service limits apply</p>
          </div>
          <span class="operation-chip is-idle" id="jog-chip">IDLE</span>
        </div>

        <div class="axis-tabs" id="axis-tabs" role="tablist" aria-label="Robot axis">
          ${q.map((t,e)=>`
              <button
                class="axis-tab${e===0?" is-selected":""}"
                type="button"
                role="tab"
                aria-selected="${e===0}"
                data-axis="${t.id}"
              >${t.label}</button>
            `).join("")}
        </div>

        <div class="axis-position">
          <div>
            <span class="axis-overline">CURRENT POSITION</span>
            <h3 id="axis-name">Slide</h3>
          </div>
          <div class="position-value-wrap">
            <strong id="axis-position">—</strong>
            <span id="axis-unit">mm</span>
          </div>
          <div class="axis-health" id="axis-health">
            <span></span> Awaiting axis data
          </div>
        </div>

        <div class="jog-presets" aria-label="Preset relative movements">
          <button class="jog-button is-negative" type="button" data-delta="-10">−10</button>
          <button class="jog-button is-negative" type="button" data-delta="-1">−1</button>
          <div class="jog-axis-line" aria-hidden="true"><span></span></div>
          <button class="jog-button is-positive" type="button" data-delta="1">+1</button>
          <button class="jog-button is-positive" type="button" data-delta="10">+10</button>
        </div>

        <form class="custom-jog" id="jog-form">
          <label for="custom-delta">
            <span>Custom delta</span>
            <div class="input-with-unit compact-input">
              <input id="custom-delta" name="delta" type="number" step="any" value="5.0" required />
              <span id="custom-unit">mm</span>
            </div>
          </label>
          <button class="button button-primary" type="submit" id="jog-move-button">
            Move axis
          </button>
        </form>

        <p class="safety-note">
          <span aria-hidden="true">i</span>
          Jog sends only a relative delta. Limits and motion authorization remain in the Robot Service.
        </p>
      </section>

      <section class="card vision-card" aria-labelledby="vision-heading">
        <div class="card-heading vision-heading">
          <div>
            <p class="section-index">LIVE / MACHINE VISION</p>
            <h2 id="vision-heading">RealSense Vision</h2>
            <p class="card-subtitle">Shared YOLO pipeline · TCP remains active</p>
          </div>
          <span class="operation-chip" id="vision-health-chip">CHECKING</span>
        </div>

        <div class="vision-streams">
          <figure class="vision-feed">
            <figcaption>
              <span>01</span>
              <div>
                <strong>YOLO Detection</strong>
                <small>RGB · XYZ · Diameter</small>
              </div>
            </figcaption>
            <div class="vision-frame vision-frame-color">
              <img
                src="${C}/video"
                alt="YOLO 实时彩色识别画面"
                draggable="false"
              />
            </div>
          </figure>

          <figure class="vision-feed">
            <figcaption>
              <span>02</span>
              <div>
                <strong>Aligned Depth</strong>
                <small>RealSense depth map</small>
              </div>
            </figcaption>
            <div class="vision-frame vision-frame-depth">
              <img
                src="${C}/video"
                alt="RealSense 实时深度画面"
                draggable="false"
              />
            </div>
          </figure>
        </div>

        <div class="vision-size-policy" aria-label="Vision target size policy">
          <div class="vision-policy-heading">
            <span>PROTOCOL V1 · SIZE CLASS</span>
            <small>Measured planar diameter</small>
          </div>
          <div class="vision-size-legend">
            <span class="is-below"><i></i>&lt; 42 mm · NOT RETURNED</span>
            <span class="is-normal"><i></i>42–52 mm · NORMAL</span>
            <span class="is-oversized"><i></i>&gt; 52 mm · OVERSIZED</span>
          </div>
          <p>
            Normal and oversized targets share the same confidence ranking.
            The selected TCP response always includes <code>size_class</code>.
          </p>
        </div>

        <div class="vision-address">
          <span class="footer-dot"></span>
          <span>${C}</span>
        </div>
      </section>

      <section class="card manual-tcp-card" aria-labelledby="manual-tcp-heading">
        <div class="card-heading">
          <div>
            <p class="section-index">03 / MANUAL CARTESIAN</p>
            <h2 id="manual-tcp-heading">Manual TCP Target</h2>
            <p class="card-subtitle">Base Frame · Enter X / Y / Z / Yaw</p>
          </div>
          <span class="operation-chip is-idle" id="manual-tcp-chip">IDLE</span>
        </div>

        <form id="tcp-form" class="tcp-form manual-tcp-form">
          <div class="coordinate-grid">
            ${w("x","X","x_mm","mm")}
            ${w("y","Y","y_mm","mm")}
            ${w("z","Z","z_mm","mm")}
            ${w("yaw","Yaw","yaw_deg","deg")}
          </div>
          <div class="action-row">
            <button class="button button-secondary button-large" id="plan-button" type="submit">
              <span class="button-kicker">CHECK PATH</span>
              Plan
            </button>
            <button class="button button-primary button-large" id="execute-button" type="button">
              <span class="button-kicker">SEND MANUAL TARGET</span>
              <span>Execute</span>
            </button>
          </div>
        </form>
      </section>

      <section class="card suction-card" aria-labelledby="suction-heading">
        <div class="card-heading suction-heading">
          <div>
            <p class="section-index">03 / END EFFECTOR</p>
            <h2 id="suction-heading">Vacuum Pump</h2>
            <p class="card-subtitle">Direct pump control · STOP always switches the pump off</p>
          </div>
          <span class="operation-chip is-idle" id="suction-chip">UNKNOWN</span>
        </div>
        <div class="suction-controls">
          <p>
            <strong>Air pump command</strong>
            <span>Start suction for gripping, or return the suction output to idle.</span>
          </p>
          <div class="suction-actions">
            <button class="button button-primary" id="pump-on-button" type="button">
              Pump ON
            </button>
            <button class="button button-secondary" id="pump-off-button" type="button">
              Pump OFF
            </button>
          </div>
        </div>
      </section>

      <section class="feedback-bar is-neutral" id="feedback-bar" aria-live="polite">
        <div class="feedback-icon" id="feedback-icon" aria-hidden="true">·</div>
        <div class="feedback-copy">
          <span id="feedback-label">SYSTEM FEEDBACK</span>
          <strong id="feedback-title">Console ready</strong>
          <p id="feedback-message">No motion command is sent when this page loads.</p>
        </div>
        <time id="feedback-time">—</time>
      </section>
    </main>

    <footer class="console-footer">
      <span><i class="footer-dot"></i> LOCAL CONTROL CONSOLE</span>
      <span>HTTP · 1 s status poll</span>
    </footer>
  </div>
`;const s={robotState:document.querySelector("#robot-state"),robotMode:document.querySelector("#robot-mode"),statusLight:document.querySelector("#status-light"),connectionCopy:document.querySelector("#connection-copy"),startupButton:document.querySelector("#startup-button"),startupLabel:document.querySelector("#startup-label"),returnButton:document.querySelector("#return-button"),stopButton:document.querySelector("#stop-button"),tcpForm:document.querySelector("#tcp-form"),planButton:document.querySelector("#plan-button"),executeButton:document.querySelector("#execute-button"),scanExecuteButton:document.querySelector("#scan-execute-button"),scanExecuteLabel:document.querySelector("#scan-execute-label"),pickOneButton:document.querySelector("#pick-one-button"),pickOneLabel:document.querySelector("#pick-one-label"),pickAllButton:document.querySelector("#pick-all-button"),pickAllLabel:document.querySelector("#pick-all-label"),scanAllPositionsButton:document.querySelector("#scan-all-positions-button"),scanAllPositionsLabel:document.querySelector("#scan-all-positions-label"),scanPositionGrid:document.querySelector("#scan-position-grid"),scanSelection:document.querySelector("#scan-selection"),tcpChip:document.querySelector("#tcp-chip"),manualTcpChip:document.querySelector("#manual-tcp-chip"),planPanel:document.querySelector("#plan-panel"),manualTcpCard:document.querySelector(".manual-tcp-card"),workspace:document.querySelector(".workspace"),tcpCard:document.querySelector(".tcp-card"),jogCard:document.querySelector(".jog-card"),visionCard:document.querySelector(".vision-card"),visionHealthChip:document.querySelector("#vision-health-chip"),suctionCard:document.querySelector(".suction-card"),tcpPoseHealth:document.querySelector("#tcp-pose-health"),tcpPoseX:document.querySelector("#current-tcp-x"),tcpPoseY:document.querySelector("#current-tcp-y"),tcpPoseZ:document.querySelector("#current-tcp-z"),tcpPoseYaw:document.querySelector("#current-tcp-yaw"),axisTabs:document.querySelector("#axis-tabs"),axisName:document.querySelector("#axis-name"),axisPosition:document.querySelector("#axis-position"),axisUnit:document.querySelector("#axis-unit"),axisHealth:document.querySelector("#axis-health"),jogForm:document.querySelector("#jog-form"),jogMoveButton:document.querySelector("#jog-move-button"),customUnit:document.querySelector("#custom-unit"),jogChip:document.querySelector("#jog-chip"),suctionChip:document.querySelector("#suction-chip"),pumpOnButton:document.querySelector("#pump-on-button"),pumpOffButton:document.querySelector("#pump-off-button"),feedbackBar:document.querySelector("#feedback-bar"),feedbackIcon:document.querySelector("#feedback-icon"),feedbackLabel:document.querySelector("#feedback-label"),feedbackTitle:document.querySelector("#feedback-title"),feedbackMessage:document.querySelector("#feedback-message"),feedbackTime:document.querySelector("#feedback-time")};s.manualTcpCard.append(s.planPanel);const F=document.createElement("div");F.className="workspace-column workspace-column-left";const D=document.createElement("div");D.className="workspace-column workspace-column-right";s.workspace.prepend(F,D);F.append(s.tcpCard,s.jogCard,s.suctionCard);D.append(s.visionCard,s.manualTcpCard);s.startupButton.addEventListener("click",mt);s.returnButton.addEventListener("click",ft);s.stopButton.addEventListener("click",gt);s.tcpForm.addEventListener("submit",yt);s.executeButton.addEventListener("click",Pt);s.scanExecuteButton.addEventListener("click",()=>{f!==null&&St(f)});s.pickOneButton.addEventListener("click",ht);s.pickAllButton.addEventListener("click",bt);s.scanAllPositionsButton.addEventListener("click",vt);s.scanPositionGrid.addEventListener("click",xt);s.axisTabs.addEventListener("click",kt);s.jogForm.addEventListener("submit",Ct);s.pumpOnButton.addEventListener("click",()=>Z("grip"));s.pumpOffButton.addEventListener("click",()=>Z("idle"));document.querySelectorAll("[data-delta]").forEach(t=>{t.addEventListener("click",()=>et(Number(t.dataset.delta)))});K();A();h();window.setInterval(h,1e3);W();window.setInterval(W,3e3);function w(t,e,n,a){return`
    <label class="coordinate-field" for="tcp-${t}">
      <span class="coordinate-label">${e}</span>
      <div class="input-with-unit">
        <input
          id="tcp-${t}"
          name="${n}"
          type="number"
          step="any"
          inputmode="decimal"
          placeholder="0.000"
          required
        />
        <span>${a}</span>
      </div>
    </label>
  `}function R(t,e,n){return`
    <div class="current-tcp-value">
      <span>${e}</span>
      <strong id="current-tcp-${t}">—</strong>
      <small>${n}</small>
    </div>
  `}async function W(){if(!B){B=!0;try{const t=await fetch(`${C}/health`,{cache:"no-store",signal:AbortSignal.timeout(2500)});if(!t.ok)throw new Error(`HTTP ${t.status}`);const e=await t.json();if(e?.status!=="ok")throw new Error("invalid health response");const n=e.stream_ready===!0;c(s.visionHealthChip,"success",n?"LIVE":"READY"),s.visionHealthChip.title=n?`MJPEG streaming · ${Number(e.clients??0)} client(s)`:"Vision server is online and waiting for a frame"}catch{c(s.visionHealthChip,"error","OFFLINE"),s.visionHealthChip.title=`Cannot reach ${C}/health`}finally{B=!1}}}async function h({forceAxisRefresh:t=!1,forceTcpRefresh:e=!1}={}){if(T)await T;else{const n=rt();T=n;try{await n}finally{T===n&&(T=null)}}t&&await lt(),e&&await Tt()}async function rt(){try{d=await g.getStatus(),ut(d);const t=Date.now(),e=H(d.state,o);e&&t-M>=2e3?(M=t,z({quiet:!0})):!e&&!E&&U(d.state);const n=J(d.state,o);n&&!N?(N=!0,Q({quiet:!0})):!n&&!O&&(N=!1,tt(d.state))}catch(t){dt(t)}}async function lt(){H(d?.state,o)?(M=Date.now(),await z({quiet:!0})):E||U(d?.state)}function ut(t){const e=String(t.state??"unknown").toLowerCase(),n=String(t.mode??"unknown");s.robotState.textContent=e.toUpperCase(),s.robotMode.textContent=n.toUpperCase(),s.statusLight.className=`status-light is-${pt(e)}`,s.connectionCopy.textContent=t.fault?"FAULT REPORTED":"API ONLINE",s.connectionCopy.classList.toggle("is-error",!!t.fault),s.connectionCopy.classList.add("is-online"),A()}function dt(t){d=null,s.robotState.textContent="OFFLINE",s.robotMode.textContent="—",s.statusLight.className="status-light is-offline",s.connectionCopy.textContent=I(t),s.connectionCopy.className="connection-copy is-error",A()}function pt(t){return t==="ready"?"ready":["starting","observing","planning","executing"].includes(t)?"busy":t==="fault"?"fault":["created","disabled","shutdown"].includes(t)?"standby":"offline"}function U(t){const e=String(t??"unknown").toLowerCase();if(["ready","disabled"].includes(e)){s.axisHealth.className="axis-health",s.axisHealth.innerHTML="<span></span> Axis refresh paused during request";return}const n=e==="fault"?"Position refresh unavailable while Robot Service is FAULT":`Position refresh deferred while Service is ${e.toUpperCase()}`;s.axisHealth.className=`axis-health ${e==="fault"?"is-warning":""}`,s.axisHealth.innerHTML="<span></span>",s.axisHealth.append(document.createTextNode(` ${n}`))}async function mt(){if(!o.startup){p("startup",!0),r("sending","Startup requested","Waiting for the Robot Service to initialize.");try{await g.startup(),r("success","Startup complete","Robot Service accepted the startup request.")}catch(t){b("Startup failed",t)}finally{p("startup",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}}async function ft(){if(!o.returnToStartup){p("returnToStartup",!0),r("moving","Returning to startup","Executing the configured startup-safe pose.");try{await g.returnToStartup(),r("success","Return complete","Robot reached the configured startup-safe pose.")}catch(t){b("Return failed",t)}finally{p("returnToStartup",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}}async function gt(){if(o.stop)return;S=!0;const t=++k;p("stop",!0),r("moving","STOP sending","Requesting a coordinated stop from the Robot Service.");try{await g.stop(),t===k&&(c(s.suctionChip,"success","OFF"),r("success","STOP accepted","Motion stopped and the vacuum pump was switched off."))}catch(e){t===k&&(c(s.suctionChip,"error","UNKNOWN"),b("STOP failed",e))}finally{p("stop",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}async function ht(){const t=f;if(!(t===null||o.scanPick)){S=!1,v="one",p("scanPick",!0),c(s.tcpChip,"busy","PICKING ONE"),r("moving",`Picking one target at position ${t}`,"One pick-one request will be sent. It will not repeat automatically.");try{const e=await g.pickOneAtScanPosition(t),n=e?.visited_scan_positions?.find(l=>Number(l?.scan_index)===t)??e?.visited_scan_positions?.[0],a=String(n?.final_reason??""),i=Number(e?.total_picked??n?.picked_count??0);if(a==="no_target"){c(s.tcpChip,"success","WAITING"),r("success",`No target at position ${t}`,"The single pick-one request completed without a visible target. No retry was sent.");return}if(a.startsWith("target_rejected:")){c(s.tcpChip,"error","REJECTED"),r("error",`Target rejected at position ${t}`,`${a}. The single pick-one operation has stopped.`);return}if(a==="picked_and_placed_unverified"||i>0){c(s.tcpChip,"success","COMPLETE"),r("success",`Pick One complete at position ${t}`,`Processed ${Math.max(i,1)} target. No additional pick-one request was sent.`);return}c(s.tcpChip,"error","STOPPED"),r("error","Unexpected pick result",`The backend returned ${a||e?.result||"an unknown result"}. No retry was sent.`)}catch(e){c(s.tcpChip,"error","ERROR"),b(`Position ${t} Pick One failed`,e)}finally{v=null,p("scanPick",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}}async function bt(){const t=f;if(t===null||o.scanPick)return;S=!1,v="all",p("scanPick",!0),c(s.tcpChip,"busy","PICKING ALL");let e=0;try{for(;!S;){r("moving",`Picking at position ${t}`,e?`${e} target${e===1?"":"s"} processed. Checking for another visible mushroom.`:"Checking the selected camera view for a mushroom.");const n=await g.pickOneAtScanPosition(t),a=n?.visited_scan_positions?.find(l=>Number(l?.scan_index)===t)??n?.visited_scan_positions?.[0],i=String(a?.final_reason??"");if(e+=Number(n?.total_picked??a?.picked_count??0),i==="no_target"){c(s.tcpChip,"success","WAITING"),r("success",`Position ${t} clear`,`No more visible mushrooms were reported. Processed ${e}; robot remains at position ${t}.`);return}if(i.startsWith("target_rejected:")){c(s.tcpChip,"error","REJECTED"),r("error",`Target rejected at position ${t}`,`${i}. Automatic picking stopped; the robot remains assigned to this position.`);return}if(i!=="picked_and_placed_unverified"&&Number(n?.total_picked??0)<=0){c(s.tcpChip,"error","STOPPED"),r("error","Unexpected pick result",`The backend returned ${i||n?.result||"an unknown result"}. No further pick request was sent.`);return}}}catch(n){c(s.tcpChip,"error","ERROR"),b(`Position ${t} picking failed`,n)}finally{v=null,p("scanPick",!1),S&&r("neutral","Automatic picking stopped",`No further pick request will be sent for position ${t}.`),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}async function vt(){if(!o.scanPick){S=!1,v="allPositions",p("scanPick",!0),c(s.tcpChip,"busy","SCANNING ALL"),r("moving","Picking across all positions","The Robot Service is traversing all four configured scan positions.");try{const t=await g.scanAndPick(),e=Array.isArray(t?.visited_scan_positions)?t.visited_scan_positions:[],n=Number(t?.total_picked??0),a=e.map(l=>{const u=Number(l?.scan_index),m=Number(l?.picked_count??0),y=String(l?.final_reason??"unknown");return`P${Number.isFinite(u)?u:"?"}: ${m} (${y})`}).join(" · ");if(S){c(s.tcpChip,"idle","STOPPED"),r("neutral","All-position picking stopped",`Visited ${e.length} of ${$.length} positions and processed ${n} target${n===1?"":"s"}.`);return}const i=t?.result==="completed";c(s.tcpChip,i?"success":"error",i?"COMPLETE":"STOPPED"),r(i?"success":"error",i?"All positions complete":"All-position picking stopped early",`Visited ${e.length} of ${$.length} positions · Processed ${n} target${n===1?"":"s"}${a?` · ${a}`:""}`)}catch(t){S?(c(s.tcpChip,"idle","STOPPED"),r("neutral","All-position picking stopped","The scan-pick request ended after the operator sent STOP.")):(c(s.tcpChip,"error","ERROR"),b("All-position picking failed",t))}finally{v=null,p("scanPick",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}}async function Z(t){if(o.suction)return;const e=t==="grip",n=++k;_=t,p("suction",!0),c(s.suctionChip,"busy",e?"STARTING":"STOPPING"),r("sending",e?"Starting vacuum pump":"Stopping vacuum pump",e?"Sending the suction grip command.":"Returning suction control to idle.");try{await g.setSuction(t),n===k&&(c(s.suctionChip,"success",e?"ON":"OFF"),r("success",e?"Vacuum pump started":"Vacuum pump stopped",e?"The grip command was accepted.":"The idle command was accepted."))}catch(a){n===k&&(c(s.suctionChip,"error","ERROR"),b(e?"Pump start failed":"Pump stop failed",a))}finally{_=null,p("suction",!1),await h()}}async function yt(t){t.preventDefault();const e=X();if(!(!e||o.tcpPlan||o.tcpExecute||o.jog)){p("tcpPlan",!0),c(s.manualTcpChip,"busy","PLANNING"),r("sending","Planning target",st(e));try{const n=await g.planBaseTarget(e);V(n),c(s.manualTcpChip,"success","PLANNED"),r("success","Plan ready",Et(n))}catch(n){c(s.manualTcpChip,"error","REJECTED"),b("Plan failed",n)}finally{p("tcpPlan",!1),await h({forceAxisRefresh:!0})}}}async function Pt(){const t=X();if(!(!t||o.tcpPlan||o.tcpExecute||o.jog)){p("tcpExecute",!0),c(s.manualTcpChip,"busy","MOVING"),r("moving","Executing Base target",st(t));try{const e=await g.executeBaseTarget(t);e?.plan&&V(e.plan),c(s.manualTcpChip,"success",e?.executed===!1?"DRY RUN":"COMPLETE"),r("success",e?.executed===!1?"Dry-run complete":"Motion complete",e?.message??"Robot Service completed the Base target request.")}catch(e){c(s.manualTcpChip,"error","ERROR"),b("Execute failed",e)}finally{p("tcpExecute",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}}async function St(t){if(!(o.tcpPlan||o.tcpExecute||o.jog)){p("tcpExecute",!0),c(s.tcpChip,"busy","MOVING"),r("moving",`Moving to scan position ${t}`,`Requesting configured scan position ${t}.`);try{const e=await g.moveToScanPosition(t);e?.plan&&V(e.plan);const n=e?.executed===!1;c(s.tcpChip,"success",n?"DRY RUN":"COMPLETE"),r("success",n?`Position ${t} dry-run complete`:`Arrived at scan position ${t}`,e?.message??(n?"The position was planned; no motion command was submitted.":"Robot Service completed the configured scan-position move."))}catch(e){c(s.tcpChip,"error","ERROR"),b(`Position ${t} move failed`,e)}finally{p("tcpExecute",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}}function xt(t){const e=t.target.closest("[data-scan-position]");if(!e||e.disabled)return;const n=Number(e.dataset.scanPosition);$.includes(n)&&(f=n,K(),A(),r("neutral",`Scan position ${n} selected`,"Press Execute to move. No motion command has been sent yet."))}function K(){s.scanPositionGrid.querySelectorAll("[data-scan-position]").forEach(e=>{const n=Number(e.dataset.scanPosition)===f;e.classList.toggle("is-selected",n),e.setAttribute("aria-pressed",String(n))});const t=f!==null;s.scanSelection.textContent=t?`Position ${f} selected`:"Select a scan position",s.scanSelection.classList.toggle("is-selected",t),s.scanExecuteLabel.textContent=t?`Execute Position ${f}`:"Select Position"}function X(){if(!s.tcpForm.reportValidity())return null;const t=new FormData(s.tcpForm),e={x_mm:Number(t.get("x_mm")),y_mm:Number(t.get("y_mm")),z_mm:Number(t.get("z_mm")),yaw_deg:Number(t.get("yaw_deg"))};return Object.values(e).every(Number.isFinite)?e:(r("error","Invalid target","All TCP fields must contain finite numbers."),null)}function kt(t){const e=t.target.closest("[data-axis]");e&&(P=q.find(n=>n.id===e.dataset.axis)??q[0],s.axisTabs.querySelectorAll("[data-axis]").forEach(n=>{const a=n.dataset.axis===P.id;n.classList.toggle("is-selected",a),n.setAttribute("aria-selected",String(a))}),s.axisName.textContent=P.label,s.axisUnit.textContent=P.unit,s.customUnit.textContent=P.unit,s.axisPosition.textContent="—",s.axisHealth.className="axis-health",s.axisHealth.innerHTML="<span></span> Reading axis state",H(d?.state,o)?z():U(d?.state))}async function z({quiet:t=!1}={}){if(E)return;const e=P;E=!0;try{const n=await g.getAxisState(e.id);if(e.id!==P.id)return;const a=n.position_unit||e.unit;s.axisPosition.textContent=x(n.current_position),s.axisUnit.textContent=a,s.customUnit.textContent=a;const i=n.connected&&n.position_valid&&!n.faulted,l=n.faulted?n.fault_message||`Fault ${n.fault_code??"reported"}`:n.connected?n.position_valid?n.busy?"Axis moving":"Axis ready":"Position unavailable":"Axis disconnected";s.axisHealth.className=`axis-health ${i?"is-healthy":"is-warning"}`,s.axisHealth.innerHTML="<span></span>",s.axisHealth.append(document.createTextNode(` ${l}`))}catch(n){if(e.id!==P.id)return;s.axisHealth.className="axis-health is-warning",s.axisHealth.innerHTML="<span></span>",s.axisHealth.append(document.createTextNode(` ${I(n)}`)),t||b(`${e.label} state unavailable`,n)}finally{E=!1}}async function Tt(){J(d?.state,o)?await Q({quiet:!0}):tt(d?.state)}async function Q({quiet:t=!1}={}){if(!O){N=!0,O=!0,s.tcpPoseHealth.className="tcp-pose-health is-reading",s.tcpPoseHealth.textContent="Reading pose";try{const e=await g.getCurrentTcpPose();s.tcpPoseX.textContent=x(e.x_mm),s.tcpPoseY.textContent=x(e.y_mm),s.tcpPoseZ.textContent=x(e.z_mm),s.tcpPoseYaw.textContent=x(e.yaw_deg),s.tcpPoseHealth.className="tcp-pose-health is-healthy",s.tcpPoseHealth.textContent="Position verified"}catch(e){s.tcpPoseHealth.className="tcp-pose-health is-warning",s.tcpPoseHealth.textContent=I(e),t||b("Current TCP unavailable",e)}finally{O=!1}}}function tt(t){const e=String(t??"unknown").toLowerCase();s.tcpPoseHealth.className="tcp-pose-health",s.tcpPoseHealth.textContent=["ready","disabled"].includes(e)?"Pose refresh paused during request":`Pose refresh deferred · ${e.toUpperCase()}`}function Ct(t){if(t.preventDefault(),!s.jogForm.reportValidity())return;const e=Number(new FormData(s.jogForm).get("delta"));if(!Number.isFinite(e)){r("error","Invalid Jog delta","Delta must be a finite number.");return}et(e)}async function et(t){if(o.tcpPlan||o.tcpExecute||o.jog)return;const e=P;p("jog",!0),c(s.jogChip,"busy","MOVING"),r("moving",`Moving ${e.label}`,`${Y(t)} ${e.unit} relative move requested.`);try{const n=await g.moveAxisRelative(e.id,t);c(s.jogChip,"success","COMPLETE"),r("success",`${e.label} move complete`,n?.message??`Relative move ${Y(t)} ${e.unit} completed.`)}catch(n){c(s.jogChip,"error","ERROR"),b(`${e.label} move failed`,n)}finally{p("jog",!1),await h({forceAxisRefresh:!0,forceTcpRefresh:!0})}}function V(t){const e=Array.isArray(t?.stages)?t.stages:[],n=e.at(-1)?.solution,a=e.map(u=>String(u.kind||"stage").toUpperCase()),i=[["Path",a.length?a.join(" → "):"Plan accepted"],["Workspace",t?.current_workspace_side&&t?.target_workspace_side?`${t.current_workspace_side} → ${t.target_workspace_side}`:"—"],["Clearance",t?.requires_side_switch_clearance?`${x(t.clearance_lift_mm)} mm lift`:"Not required"],["Stages",e.length?String(e.length):"—"]],l=n?`
      <div class="target-strip">
        ${[["SLIDE",n.slide_mm,"mm"],["Z",n.z_mm,"mm"],["SHOULDER",n.shoulder_deg,"deg"],["ELBOW",n.elbow_deg,"deg"],["ROTATION",n.rotation_deg,"deg"]].map(([u,m,y])=>`
              <div><span>${u}</span><strong>${j(x(m))}</strong><small>${y}</small></div>
            `).join("")}
      </div>
    `:"";s.planPanel.className="plan-panel",s.planPanel.innerHTML=`
    <div class="plan-title-row">
      <div><span class="plan-check">✓</span><strong>Plan result</strong></div>
      <span>${e.length?`${e.length} stage${e.length===1?"":"s"}`:"Accepted"}</span>
    </div>
    <div class="plan-summary">
      ${i.map(([u,m])=>`<div><span>${u}</span><strong>${j(m)}</strong></div>`).join("")}
    </div>
    ${l}
    <details class="plan-details">
      <summary>Full planning response</summary>
      <pre>${j(JSON.stringify(t,null,2))}</pre>
    </details>
  `}function Et(t){const e=Array.isArray(t?.stages)?t.stages.length:0;return e?`${e} planning stage${e===1?"":"s"} returned by the Robot Service.`:"Robot Service accepted the target plan."}function A(){const t=ct(o,d?.state,d?.mode);s.startupButton.disabled=!t.startup,s.returnButton.disabled=!t.returnToStartup,s.planButton.disabled=!t.tcpPlan;const e=d?.mode!=="read-only"&&d?.capabilities?.base_frame_motion!==!1;s.executeButton.disabled=!t.tcpExecute,s.scanExecuteButton.disabled=f===null||!t.tcpExecute||!e;const n=d?.state==="ready"&&d?.mode==="execute"&&d?.capabilities?.pick_planning===!0&&!Object.entries(o).some(([m,y])=>m!=="stop"&&m!=="scanPick"&&y),a=f!==null&&n;s.pickOneButton.disabled=!a||o.scanPick,s.pickAllButton.disabled=!a||o.scanPick,s.scanAllPositionsButton.disabled=!n||o.scanPick,s.jogMoveButton.disabled=!t.jog;const i=t.suction&&d?.capabilities?.suction_command!==!1;s.pumpOnButton.disabled=!i,s.pumpOffButton.disabled=!i,document.querySelectorAll(".jog-button, .axis-tab").forEach(m=>{m.disabled=!t.jog});const l=Object.values(o).some(Boolean);s.tcpForm.querySelectorAll(".coordinate-field input").forEach(m=>{m.disabled=l}),s.scanPositionGrid.querySelectorAll("[data-scan-position]").forEach(m=>{m.disabled=l}),s.stopButton.disabled=!t.stop;const u=String(d?.state??"").toLowerCase();s.startupLabel.textContent=u==="ready"?"Started":"Startup",s.startupButton.classList.toggle("is-loading",o.startup),s.returnButton.classList.toggle("is-loading",o.returnToStartup),s.planButton.classList.toggle("is-loading",o.tcpPlan),s.executeButton.classList.toggle("is-loading",o.tcpExecute),s.scanExecuteButton.classList.toggle("is-loading",o.tcpExecute),s.pickOneButton.classList.toggle("is-loading",o.scanPick&&v==="one"),s.pickAllButton.classList.toggle("is-loading",o.scanPick&&v==="all"),s.scanAllPositionsButton.classList.toggle("is-loading",o.scanPick&&v==="allPositions"),s.pickOneLabel.textContent=o.scanPick&&v==="one"?`Picking One at Position ${f}`:f===null?"Select Position First":`Pick One at Position ${f}`,s.pickAllLabel.textContent=o.scanPick&&v==="all"?`Picking All at Position ${f}`:f===null?"Select Position First":`Pick All at Position ${f}`,s.scanAllPositionsLabel.textContent=o.scanPick&&v==="allPositions"?"Picking All Positions":"Pick All Positions",s.jogMoveButton.classList.toggle("is-loading",o.jog),s.pumpOnButton.classList.toggle("is-loading",o.suction&&_==="grip"),s.pumpOffButton.classList.toggle("is-loading",o.suction&&_==="idle"),s.stopButton.classList.toggle("is-loading",o.stop)}function p(t,e){o[t]=e,A()}function c(t,e,n){t.className=`operation-chip is-${e}`,t.textContent=n}function r(t,e,n){const a={neutral:"·",sending:"↗",moving:"↻",success:"✓",error:"!"},i={neutral:"SYSTEM FEEDBACK",sending:"SENDING",moving:"MOVING",success:"SUCCESS",error:"ERROR"};s.feedbackBar.className=`feedback-bar is-${t}`,s.feedbackIcon.textContent=a[t]??"·",s.feedbackLabel.textContent=i[t]??i.neutral,s.feedbackTitle.textContent=e,s.feedbackMessage.textContent=n,s.feedbackTime.textContent=new Intl.DateTimeFormat(void 0,{hour:"2-digit",minute:"2-digit",second:"2-digit"}).format(new Date)}function b(t,e){const n=e instanceof L&&e.status?`HTTP ${e.status} · `:"";r("error",t,`${n}${I(e)}`)}function I(t){return t instanceof Error?t.message:"Unknown Robot API error."}function st(t){return`X ${t.x_mm} · Y ${t.y_mm} · Z ${t.z_mm} mm · Yaw ${t.yaw_deg} deg`}function x(t){return t==null||!Number.isFinite(Number(t))?"—":Number(t).toLocaleString(void 0,{maximumFractionDigits:3})}function Y(t){return t>0?`+${t}`:String(t)}function j(t){return String(t).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;")}
