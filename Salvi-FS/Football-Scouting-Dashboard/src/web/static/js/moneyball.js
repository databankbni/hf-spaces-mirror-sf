document.addEventListener('DOMContentLoaded', async () => {
    const modeSelect = document.getElementById('mode-select');
    const metric1Select = document.getElementById('metric1-select');
    const metric2Select = document.getElementById('metric2-select');
    const metric1Group = document.getElementById('metric1-group');
    const metric2Group = document.getElementById('metric2-group');
    const runBtn = document.getElementById('run-query');
    const modeDesc = document.getElementById('mode-desc');

    let metric1Choice = null;
    let metric2Choice = null;

    // Tabs
    const tabs = document.querySelectorAll('.mb-tab');
    tabs.forEach(t => {
        t.addEventListener('click', () => {
            tabs.forEach(tt => tt.classList.remove('active'));
            t.classList.add('active');
            if (t.dataset.tab === 'proactive') {
                if (document.getElementById('hidden-gems-desc')) document.getElementById('hidden-gems-desc').classList.remove('hidden');
                document.getElementById('tab-philosophies').classList.add('hidden');
                document.getElementById('run-query').classList.add('hidden');
                document.getElementById('suggest-btn').classList.remove('hidden');
                if (document.getElementById('philosophy-scale-info')) document.getElementById('philosophy-scale-info').style.display = 'none';
            } else {
                if (document.getElementById('hidden-gems-desc')) document.getElementById('hidden-gems-desc').classList.add('hidden');
                document.getElementById('tab-philosophies').classList.remove('hidden');
                document.getElementById('run-query').classList.remove('hidden');
                document.getElementById('suggest-btn').classList.add('hidden');
                if (document.getElementById('philosophy-scale-info')) document.getElementById('philosophy-scale-info').style.display = 'block';
            }
        });
    });

    // Fetch columns
    try {
        const res = await fetch('/api/moneyball/columns');
        const data = await res.json();
        const options = data.columns.map(c => ({ value: c, label: c }));
        
        metric1Choice = new Choices(metric1Select, { choices: options, searchEnabled: true, itemSelectText: '' });
        metric2Choice = new Choices(metric2Select, { choices: options, searchEnabled: true, itemSelectText: '' });
        window.smartChoices = await initSmartCompetitionFilter('smart-competitions');
    } catch (e) {
        console.error("Failed to load columns", e);
    }

    // Handle Mode change
    const descriptions = {
        'A': 'Finds elite output players trapped in low-tier leagues.',
        'B': 'Evaluates progressive actions and threat creation.',
        'C': 'Evaluates defensive efficiency and spatial control.',
        'D': 'Finds unicorns who maintain high accuracy despite massive volume.',
        'E': 'Finds players with high Expected output but low Actual output (unlucky).',
        'VOL_ANOM': 'Rewards players who consistently find themselves in dangerous areas.',
        'SNIPER': 'Highlights highly efficient finishers who do not waste possessions.',
        'OFF_ANCHOR': 'Identifies attackers who excel at holding up play and maintaining possession.',
        'BOX_CRASH': 'Rewards dynamic runners who can carry the ball into the penalty area.',
        'FIRST_DEF': 'Highlights attackers who excel in high-pressing systems.',
        'MANUAL': 'Create your own custom formula.'
    };

    modeSelect.addEventListener('change', (e) => {
        const mode = e.target.value;
        modeDesc.innerText = descriptions[mode] || '';
        
        if (mode === 'MANUAL') {
            metric1Group.classList.remove('hidden');
            metric2Group.classList.remove('hidden');
        } else {
            metric1Group.classList.add('hidden');
            metric2Group.classList.add('hidden');
        }
    });

    function renderCards(data) {
        const container = document.getElementById('cards-container');
        container.innerHTML = '';
        if (!data || data.length === 0) {
            container.innerHTML = '<div style="text-align: center; padding: 40px; color: rgba(255,255,255,0.3); border: 1px dashed rgba(255,255,255,0.1); border-radius: 12px;">No players matched these parameters.</div>';
            return;
        }

        data.forEach((r, i) => {
            const card = document.createElement('div');
            card.className = 'player-card';
            
            let barWidth = 0;
            let barClass = 'pc-bar';
            let customColor = '';

            const activeTab = document.querySelector('.mb-tab.active');
            const mode = document.getElementById('mode-select').value;
            
            if (activeTab && activeTab.dataset.tab === 'philosophies' && mode !== 'MANUAL' && scaleDescriptions[mode]) {
                const score = r.Score_Val;
                const legendHTML = scaleDescriptions[mode];
                const regex = /color:\s*(#[0-9a-fA-F]{3,6})[^>]*>[^<]*>\s*([\d.]+)/g;
                let match;
                let thresholds = [];
                while ((match = regex.exec(legendHTML)) !== null) {
                    thresholds.push({ color: match[1], value: parseFloat(match[2]) });
                }
                thresholds.sort((a, b) => b.value - a.value);
                
                let maxVal = thresholds.length > 0 ? thresholds[0].value * 1.2 : 5.0; 
                if (maxVal === 0) maxVal = 1.0;
                barWidth = Math.min(100, Math.max(0, (score / maxVal) * 100));
                
                for (let t of thresholds) {
                    if (score >= t.value) {
                        customColor = t.color;
                        break;
                    }
                }
                if (!customColor) customColor = 'rgba(255,255,255,0.2)'; 
            } else {
                if (r.Is_Z) {
                    barWidth = Math.min(100, Math.max(0, (r.Score_Val / 4.0) * 100));
                    if (r.Score_Val > 2.5) barClass += ' elite';
                    else if (r.Score_Val > 1.5) barClass += ' good';
                } else {
                    barWidth = 100; 
                    barClass += ' good';
                }
            }

            const styleAttr = customColor ? `width: ${barWidth}%; background-color: ${customColor} !important;` : `width: ${barWidth}%`;
            
            card.innerHTML = `
                <div class="pc-bar-container"><div class="${barClass}" style="${styleAttr}"></div></div>
                <div class="pc-rank">#${i + 1}</div>
                <img class="pc-photo" src="${r.Image || 'https://ui-avatars.com/api/?name=' + encodeURIComponent(r.Player) + '&background=1a1a1a&color=fff'}" onerror="this.src='https://ui-avatars.com/api/?name=${encodeURIComponent(r.Player)}&background=1a1a1a&color=fff'" alt="Player">
                <div class="pc-info">
                    <div class="pc-name">${r.Player} <span class="pc-pos-badge">${r.Position || '-'}</span></div>
                    <div class="pc-team">${r.Team} (${r.Season || '-'}) &bull; ${r.League} | Age: ${r.Age} | Exp: ${r.Contract_Expires}</div>
                </div>
                <div class="pc-stats">
                    <div class="stat-block" style="text-align: right; margin-right: 15px;">
                        <span class="stat-label">${r.Metric1_Label}</span>
                        <span class="stat-label">${r.Metric2_Label}</span>
                    </div>
                    <div class="stat-block">
                        <span class="stat-label">${r.Score_Label}</span>
                        <span class="stat-val">${(typeof r.Score_Val === 'number') ? r.Score_Val.toFixed(2) : r.Score_Val}</span>
                    </div>
                </div>
            `;
            card.addEventListener('click', () => {
                if (r.Wyscout_id && r.Wyscout_id !== 'Unknown' && r.Wyscout_id !== '') {
                    window.open('/report.html?id=' + encodeURIComponent(r.Wyscout_id) + '&team=' + encodeURIComponent(r.Team) + '&season=' + encodeURIComponent(r.Season || ''), '_blank');
                } else {
                    window.open('/report.html?search=' + encodeURIComponent(r.Player), '_blank');
                }
            });
            container.appendChild(card);
        });
    }

    // Run Query
    runBtn.addEventListener('click', async () => {
        const mode = modeSelect.value;
        const m1 = metric1Select.value;
        const m2 = metric2Select.value;
        
        if (mode === 'MANUAL' && !m1) {
            alert("Please select a target metric for Manual Mode.");
            return;
        }

        const smartSelect = document.getElementById("smart-competitions");
        const selectedTags = Array.from(smartSelect.selectedOptions).map(opt => opt.value);
        const selectedComps = resolveSmartCompetitions(selectedTags);

        const payload = {
            mode: mode,
            metric1: mode === 'MANUAL' ? m1 : 'dummy',
            metric2: mode === 'MANUAL' ? m2 : null,
            apply_coefficient: document.getElementById('apply-coefficient').checked,
            max_age: parseInt(document.getElementById('max-age').value) || 40,
            min_minutes: parseInt(document.getElementById('min-minutes').value) || 0,
            min_coefficient: parseFloat(document.getElementById('min-coefficient').value) || 0.0,
            competitions: selectedComps.length > 0 ? selectedComps : ["All"],
            position: document.getElementById('position-filter') ? document.getElementById('position-filter').value : null,
            top_n: parseInt(document.getElementById('top-n').value) || 25
        };

        runBtn.innerText = "Running Philosophy...";
        runBtn.disabled = true;

        try {
            const res = await fetch('/api/moneyball/query', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            
            if (!res.ok) throw new Error((await res.json()).detail || "Error running query");
            
            const data = await res.json();
            renderCards(data.results);
        } catch (e) {
            console.error(e);
            alert(e.message);
        } finally {
            runBtn.innerText = "Run Philosophy";
            runBtn.disabled = false;
        }
    });

    const suggestBtn = document.getElementById('suggest-btn');
    if (suggestBtn) {
        suggestBtn.addEventListener('click', async () => {
            suggestBtn.innerText = "Scanning...";
            suggestBtn.disabled = true;
            
            const smartSelect = document.getElementById("smart-competitions");
            const selectedTags = Array.from(smartSelect.selectedOptions).map(opt => opt.value);
            const selectedComps = resolveSmartCompetitions(selectedTags);
            
            const payload = {
                mode: 'PROACTIVE',
                metric1: 'dummy',
                metric2: null,
                apply_coefficient: document.getElementById('apply-coefficient').checked,
                max_age: parseInt(document.getElementById('max-age').value) || 40,
                min_minutes: parseInt(document.getElementById('min-minutes').value) || 0,
                min_coefficient: parseFloat(document.getElementById('min-coefficient').value) || 0.0,
                competitions: selectedComps.length > 0 ? selectedComps : ["All"],
                position: document.getElementById('position-filter') ? document.getElementById('position-filter').value : null,
                top_n: parseInt(document.getElementById('top-n').value) || 25
            };
            
            try {
                const res = await fetch('/api/moneyball/query', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload)
                });
                if (!res.ok) throw new Error((await res.json()).detail || 'Error fetching suggestions');
                
                const data = await res.json();
                renderCards(data.results);
            } catch (e) {
                console.error(e);
                alert(e.message);
            } finally {
                suggestBtn.innerHTML = "View Results";
                suggestBtn.disabled = false;
            }
        });
    }
});


const scaleDescriptions = {
    'A': '<b>Market Inefficiency (Output)</b><br>This philosophy is "Moneyball" in its purest form. It looks for players producing absurd numbers in the final third (Non-Penalty Expected Goals, Expected Assists, and Progressive Passes), but who play in lower-tier or peripheral leagues. The goal is to find the next great attacking talent before the market inflates their price, buying a player cheaply who already has the final output of an elite league star.<br><br><span style="color:#94a3b8">Good: > 0.8</span> | <span style="color:#10b981">Excellent: > 1.8</span> | <span style="color:#0ea5e9">Elite: > 2.6</span> | <span style="color:#f59e0b">Anomaly: > 4.7</span>',
    'B': '<b>Expected Threat (xT)</b><br>Based on the mathematical model by Ian Graham (ex-Liverpool), xT evaluates "Pure Threat Creation". Instead of looking only at direct assists, this philosophy sums Progressive Actions, Smart Passes (line-breaking passes), Deep Crosses, and Expected Assists (xA). The goal is to find the team\'s true "Maestro"  the player who, invisibly but lethally, carries the ball from safe zones to the opponent defense\'s maximum panic zones.<br><br><span style="color:#94a3b8">Good: > 1.3</span> | <span style="color:#10b981">Excellent: > 3.3</span> | <span style="color:#0ea5e9">Elite: > 4.7</span> | <span style="color:#f59e0b">Anomaly: > 8.7</span>',
    'C': '<b>Spatial Control (Soccermatics)</b><br>Evaluates how a player commands the pitch. Combines Progressive Passes, Passes to the Final Third, and Successful Dribbles to identify players who break lines and gain territory consistently.<br><br><span style="color:#94a3b8">Good: > 0.8</span> | <span style="color:#10b981">Excellent: > 1.8</span> | <span style="color:#0ea5e9">Elite: > 2.6</span> | <span style="color:#f59e0b">Anomaly: > 4.2</span>',
    'D': '<b>Volume vs. Efficiency Unicorns</b><br>Finds players who attempt extremely difficult actions frequently and still maintain high success rates. It multiplies High-Value Actions (Key Passes + Shots) by their accuracy. Identifies rare "Unicorns" who carry the creative burden without wasting possession.<br><br><span style="color:#94a3b8">Good: > 1.0</span> | <span style="color:#10b981">Excellent: > 2.2</span> | <span style="color:#0ea5e9">Elite: > 3.0</span> | <span style="color:#f59e0b">Unicorn: > 5.0</span>',
    'E': '<b>Expected vs. Actual (Regression)</b><br>The ultimate statistical arbitrage. Isolates players who generated immense pure goalscoring opportunities (xG + xA > 5.0) but whose actual Goals and Assists were very poor. In scouting terms: highly unlucky players (or with teammates who missed sitters). Mathematics guarantees their numbers will inevitably explode next season.<br><br><span style="color:#94a3b8">Good: > 1.2</span> | <span style="color:#10b981">Excellent: > 2.6</span> | <span style="color:#0ea5e9">Elite: > 3.4</span> | <span style="color:#f59e0b">Statistical Crime: > 4.9</span>',
    'F': '<b>The Press-Resistant Anchor</b><br>The exact profile of a deep-lying playmaker like Sergio Busquets or Rodri. Looks for the perfect "No. 6" for possession-heavy teams. Demands above-average pass accuracy, while summing Vertical Passes and Dribble Success %. Identifies players who never panic under pressure: they turn, keep the ball, and progress cleanly.<br><br><span style="color:#94a3b8">Good: > 1.0</span> | <span style="color:#10b981">Excellent: > 2.0</span> | <span style="color:#0ea5e9">Elite: > 2.6</span> | <span style="color:#f59e0b">Modern Busquets: > 3.6</span>',
    'G': '<b>High-Intensity Disruptor</b><br>The absolute "Gegenpressing" machine. Looks for volcanic, hyperactive players who choke the opponent\'s buildup. Combines Recoveries in the Opponent\'s Half, Offensive Duels, and PAdj Interceptions. The perfect philosophy to find "Hounds" who destroy high pass lines and guarantee quick attacks 30 meters from goal.<br><br><span style="color:#94a3b8">Good: > 0.6</span> | <span style="color:#10b981">Excellent: > 1.3</span> | <span style="color:#0ea5e9">Elite: > 1.8</span> | <span style="color:#f59e0b">Gattuso / Kanté: > 2.9</span>',
    'H': '<b>The Vertical Threat</b><br>A fullback\'s nightmare. Ignores passive possession wingers and focuses strictly on vertical terror. Sums Progressive Runs, Penalty Area Touches, and Shots. Identifies pure explosive players who, upon receiving the ball out wide, drive straight at the goal in constant dribbles, fearless in 1v1 situations.<br><br><span style="color:#94a3b8">Good: > 0.8</span> | <span style="color:#10b981">Excellent: > 2.0</span> | <span style="color:#0ea5e9">Elite: > 2.8</span> | <span style="color:#f59e0b">Leão / Vini Jr.: > 4.6</span>',
    'I': '<b>The Foul Magnet (Tactical Threat)</b><br>The "Grealish Effect". There are players whose main tactical weapon is creating deep frustration in opponent defenses. Sums Fouls Suffered, Offensive Duels, and Dribbles. Identifies professional provocateurs who dismantle low blocks by winning dozens of dangerous free-kicks, while forcing early yellow cards on defenders to condition the entire game.<br><br><span style="color:#94a3b8">Good: > 1.5</span> | <span style="color:#10b981">Excellent: > 3.5</span> | <span style="color:#0ea5e9">Elite: > 4.8</span> | <span style="color:#f59e0b">Hazard / Grealish: > 7.5</span>',
    'J': '<b>The Two-Way Engine</b><br>The mythical "Box-to-Box" midfielder in its most literal form. Merges the best of two worlds rarely coexisting: the ability to intercept passes (PAdj Interceptions) combined with the ability to finish or assist in the final third (npxG + xA). A tireless engine who defends his own box and arrives dangerously in the opponent\'s box.<br><br><span style="color:#94a3b8">Good: > 0.7</span> | <span style="color:#10b981">Excellent: > 1.7</span> | <span style="color:#0ea5e9">Elite: > 2.4</span> | <span style="color:#f59e0b">Absolute Engine: > 4.6</span>',
    'K': '<b>The Transition Monster</b><br>The ultimate weapon for lethal counter-attacking teams. Sums Interceptions, Progressive Runs, and Passes to the Final Third. Identifies a hyper-specific profile: the player who not only recovers the ball in constant defensive effort but has the athleticism and vision to instantly burst forward and tear up the pitch, denying the defense time to reorganize.<br><br><span style="color:#94a3b8">Good: > 1.1</span> | <span style="color:#10b981">Excellent: > 2.2</span> | <span style="color:#0ea5e9">Elite: > 2.9</span> | <span style="color:#f59e0b">Lethal Transition: > 4.7</span>',
    'L': '<b>The Spatial Invader (Space Interpreter)</b><br>Inspired by the "Raumdeuter" (Space Investigator like Thomas Müller or Inzaghi). Intentionally filters out dribblers. Instead, it highly scores those who receive many passes in the final third and take box touches resulting in Expected Goals (npxG). Finds the ghosts, the invisible players who escape marking and are always open.<br><br><span style="color:#94a3b8">Good: > 0.4</span> | <span style="color:#10b981">Excellent: > 1.5</span> | <span style="color:#0ea5e9">Elite: > 2.2</span> | <span style="color:#f59e0b">Thomas Müller: > 4.0</span>',
    'M': '<b>The Danger Zone Sniper</b><br>The crossing anomaly. It\'s relatively easy to hit blocked crosses or loop balls aimlessly. This filter rejects fake good crossers. By multiplying Crosses into the Goalie Box by Overall Accuracy, it isolates laboratory "Snipers" (like Alexander-Arnold) whose balls systematically land in the zone of maximum panic and vulnerability for defenses.<br><br><span style="color:#94a3b8">Good: > 0.0</span> | <span style="color:#10b981">Excellent: > 0.3</span> | <span style="color:#0ea5e9">Elite: > 0.7</span> | <span style="color:#f59e0b">Pinpoint Accuracy: > 2.2</span>',
    'N': '<b>The Anti-Press Sweeper</b><br>For extremely high defensive line teams relying on the Goalkeeper as the 11th outfield player in buildup. Ignores shot-stopping stats. Evaluates only GKs, summing Passes Received (team trust), Exits (sweeper anticipation), and Forward Pass Accuracy. Reveals true "Edersons", completely comfortable under high pressure.<br><br><span style="color:#94a3b8">Good: > 1.2</span> | <span style="color:#10b981">Excellent: > 2.0</span> | <span style="color:#0ea5e9">Elite: > 2.5</span> | <span style="color:#f59e0b">Ederson / Neuer: > 3.8</span>',
    'O': '<b>The Ball-Playing Defender (Next-Gen)</b><br>The ultimate exponent of building from the back. Evaluates <b>exclusively Center Backs</b> using an integrated 6-pillar analytical model. Equally sums the <i>Z-Scores</i> of Progressive Passes, Passes to Final Third, <i>Progressive Runs</i>, Smart Passes, Deep Completions, and Forward Pass Accuracy. Mathematically rewards surgical efficiency compared to peers without penalizing top volumes.<br><br><span style="color:#94a3b8">Good: > 0.5</span> | <span style="color:#10b981">Excellent: > 1.2</span> | <span style="color:#0ea5e9">Elite: > 1.6</span> | <span style="color:#f59e0b">Elite Builder: > 2.8</span> <i>(Raw values, no Coefficient)</i>',
    'VOL_ANOM': '<b>Volume & Spatial Awareness</b><br>Rewards players who consistently find themselves in dangerous areas and generate high expected goals, regardless of current conversion rate. Identifies elite attacking movement.<br><br><span style="color:#94a3b8">Good: > 1.0</span> | <span style="color:#10b981">Excellent: > 2.0</span> | <span style="color:#0ea5e9">Elite: > 2.5</span> | <span style="color:#f59e0b">Anomaly: > 3.5</span>',
    'SNIPER': '<b>The Clinical Sniper</b><br>Highlights highly efficient finishers who don\'t waste possessions. Identifies attackers with elite shot selection and precision.<br><br><span style="color:#94a3b8">Good: > 1.0</span> | <span style="color:#10b981">Excellent: > 2.0</span> | <span style="color:#0ea5e9">Elite: > 2.5</span> | <span style="color:#f59e0b">Anomaly: > 3.5</span>',
    'OFF_ANCHOR': '<b>The Offensive Anchor</b><br>Identifies attackers who excel at holding up play, winning offensive duels, and maintaining possession. The perfect link-up pivot.<br><br><span style="color:#94a3b8">Good: > 1.5</span> | <span style="color:#10b981">Excellent: > 3.0</span> | <span style="color:#0ea5e9">Elite: > 4.0</span> | <span style="color:#f59e0b">Anomaly: > 5.5</span>',
    'BOX_CRASH': '<b>The Box Crasher</b><br>Rewards dynamic runners who can carry the ball into the penalty area and create havoc. A pure transition threat.<br><br><span style="color:#94a3b8">Good: > 1.5</span> | <span style="color:#10b981">Excellent: > 3.0</span> | <span style="color:#0ea5e9">Elite: > 4.0</span> | <span style="color:#f59e0b">Anomaly: > 5.5</span>',
    'FIRST_DEF': '<b>The First Defender</b><br>Highlights attackers who excel in high-pressing systems, winning defensive duels and disrupting the opponent\'s build-up play.<br><br><span style="color:#94a3b8">Good: > 1.5</span> | <span style="color:#10b981">Excellent: > 3.0</span> | <span style="color:#0ea5e9">Elite: > 4.0</span> | <span style="color:#f59e0b">Anomaly: > 5.5</span>',
    'MANUAL': '<b>Custom Mode (Open Lab)</b><br>Take full control of the statistical engine. Allows you to select any two metrics from the 100+ available in the Wyscout database. The engine will automatically calculate the mathematical ratio between the two, or if you choose just one, it will rank players by their raw output. You can also adjust scores based on the difficulty and coefficient of each league to discover hidden gems.'
};


document.getElementById('mode-select').addEventListener('change', (e) => {
    const infoBox = document.getElementById('philosophy-scale-info');
    if(infoBox) {
        const activeTab = document.querySelector('.mb-tab.active');
        if(activeTab && activeTab.dataset.tab !== 'proactive') { infoBox.style.display = 'block'; }
        infoBox.innerHTML = scaleDescriptions[e.target.value] || '';
    }
});
// Trigger it once on load
setTimeout(() => {
    const select = document.getElementById('mode-select');
    if(select) select.dispatchEvent(new Event('change'));
}, 100);



