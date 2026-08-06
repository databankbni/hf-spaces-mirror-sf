document.addEventListener('DOMContentLoaded', async () => {
    const urlParams = new URLSearchParams(window.location.search);
    const playerId = urlParams.get('id');

    if (!playerId) {
        document.getElementById('loading').textContent = 'No player ID provided.';
        return;
    }

    let playerData = null;
    let playerPcts = null;
    let radarChartObj = null;
    let modalRadarChartObj = null;

    // We will use the dynamically detected positional template as the Key Metrics list.

    const minMins = urlParams.get('min_minutes') || 400;
    const team = urlParams.get('team');

    async function init() {
        // Fetch metadata
        try {
            const metaRes = await fetch('/api/datascouting/metadata');
            const meta = await metaRes.json();
            const compSelect = document.getElementById('baseline-comp');
            if (compSelect) {
                meta.competitions.forEach(c => {
                    const opt = document.createElement('option');
                    opt.value = c; opt.textContent = c;
                    compSelect.appendChild(opt);
                });
            }
            const posSelect = document.getElementById('baseline-pos');
            if (posSelect) {
                meta.position_groups.forEach(p => {
                    const opt = document.createElement('option');
                    opt.value = p; opt.textContent = p;
                    posSelect.appendChild(opt);
                });
            }
        } catch (e) {
            console.error("Error loading metadata", e);
        }

        // Attach event listener to recalculate button
        const recalcBtn = document.getElementById('baseline-recalc');
        if (recalcBtn) {
            recalcBtn.addEventListener('click', () => {
                const bComp = document.getElementById('baseline-comp').value;
                const bPos = document.getElementById('baseline-pos').value;
                const bMins = document.getElementById('baseline-mins').value;
                loadPlayerData(bComp, bPos, bMins);
            });
        }

        // Load initial data
        loadPlayerData(null, null, minMins);
    }

    async function loadPlayerData(bComp, bPos, bMins) {
        document.getElementById('loading').style.display = 'block';
        document.getElementById('player-content').style.display = 'none';
        
        try {
            let apiUrl = `/api/datascouting/player/${playerId}?min_minutes=${bMins}`;
            if (team) apiUrl += `&team=${encodeURIComponent(team)}`;
            if (bComp) apiUrl += `&baseline_comp=${encodeURIComponent(bComp)}`;
            if (bPos) apiUrl += `&baseline_pos=${encodeURIComponent(bPos)}`;
            if (bMins) apiUrl += `&baseline_mins=${bMins}`;
            
            const res = await fetch(apiUrl);
            if (res.ok) {
                const data = await res.json();
                playerData = data.player;
                playerPcts = data.percentiles;
                const baseline = data.baseline || {};
                
                // Update dropdowns to match actual baseline if this is the first load
                if (!bComp && baseline.competition) {
                    const cSel = document.getElementById('baseline-comp');
                    if (cSel && cSel.querySelector(`option[value="${baseline.competition}"]`)) {
                        cSel.value = baseline.competition;
                    }
                }
                if (!bPos && baseline.position_group) {
                    const pSel = document.getElementById('baseline-pos');
                    if (pSel && pSel.querySelector(`option[value="${baseline.position_group}"]`)) {
                        pSel.value = baseline.position_group;
                    }
                }
                
                // Format and display baseline info
                const poolText = `Percentiles relative to: ${baseline.competition || 'Global'} | ${baseline.position_group || 'All Pos'} | >${baseline.min_minutes || 400} mins (N=${baseline.pool_size || 0})`;
                const radarInfo = document.getElementById('radar-baseline-info');
                const modalInfo = document.getElementById('modal-baseline-info');
                if (radarInfo) radarInfo.textContent = poolText;
                if (modalInfo) modalInfo.textContent = poolText;

                renderPlayer(playerData, playerPcts);
            } else {
                document.getElementById('loading').textContent = 'Player not found.';
                document.getElementById('loading').style.display = 'block';
            }
        } catch (err) {
            console.error(err);
            document.getElementById('loading').textContent = 'Error connecting to API.';
            document.getElementById('loading').style.display = 'block';
        }
    }
    
    init();

    function renderPlayer(p, pcts) {
        document.getElementById('loading').style.display = 'none';
        document.getElementById('player-content').style.display = 'block';

        // Header Info
        document.getElementById('p-name').textContent = p['Player'] || p['Full name'] || 'Unknown';
        document.getElementById('p-team').textContent = `${p['Team'] || '-'} | ${p['Competition'] || '-'} | ${p['Primary position'] || p['Position Group'] || '-'}`;
        
        if (p['Team logo'] && p['Team logo'] !== 'nan') {
            document.getElementById('p-avatar').innerHTML = `<img src="${p['Team logo']}" alt="Team Logo" style="width:100px; height:100px; object-fit:contain;">`;
        } else {
            document.getElementById('p-avatar').textContent = '👤';
        }
        
        // Dynamic Age Calculation
        let displayAge = p['Age'] || '-';
        if (p['Birthday']) {
            const birthDate = new Date(p['Birthday']);
            const today = new Date();
            let age = today.getFullYear() - birthDate.getFullYear();
            const m = today.getMonth() - birthDate.getMonth();
            if (m < 0 || (m === 0 && today.getDate() < birthDate.getDate())) {
                age--;
            }
            displayAge = age;
        }
        document.getElementById('p-age').textContent = displayAge;
        
        document.getElementById('p-nat').textContent = p['Birth country'] || p['Passport country'] || '-';
        document.getElementById('p-foot').textContent = p['Foot'] || '-';
        document.getElementById('p-height').textContent = p['Height'] ? `${p['Height']} cm` : '-';
        
        let wsContract = p['Contract expires'] || '-';
        document.getElementById('p-contract').textContent = wsContract;
        
        let mv = p['Market value'];
        if (mv && !isNaN(mv)) {
            if (mv >= 1000000) mv = `€${(mv/1000000).toFixed(1)}M`;
            else if (mv >= 1000) mv = `€${(mv/1000).toFixed(0)}K`;
            else mv = `€${mv}`;
        }
        document.getElementById('p-value').textContent = 'Loading...';
        
        // Fetch Live Transfermarkt Data
        let liveDataUrl = `/api/datascouting/player/${playerId}/live_data`;
        if (team) {
            liveDataUrl += `?team=${encodeURIComponent(team)}`;
        }
        fetch(liveDataUrl)
            .then(r => r.json())
            .then(liveData => {
                let finalMv = mv || '-';
                if (liveData.market_value) {
                    finalMv = liveData.market_value;
                }
                document.getElementById('p-value').textContent = finalMv;
                
                // Update modal if it exists
                const modalVal = document.getElementById('modal-radar-value');
                if (modalVal) {
                    modalVal.textContent = `Market Value: ${finalMv}`;
                }
                
                if (liveData.contract_expires) {
                    document.getElementById('p-contract').textContent = liveData.contract_expires;
                }
            })
            .catch(err => {
                console.error("Error fetching live TM data", err);
                document.getElementById('p-value').textContent = mv || '-';
            });
        document.getElementById('p-mins').textContent = p['Minutes played'] || '-';
        document.getElementById('p-season').textContent = p['Season'] || '-';

        const allMetrics = Object.keys(pcts).sort();

        // 1. Populate Radar Checkboxes
        const radarSelect = document.getElementById('radar-metrics-select');
        radarSelect.innerHTML = ''; // clear

        // Define Templates
        const templates = {
            'GK': ['Conceded goals per 90', 'Shots against per 90', 'Save, %', 'Prevented goals per 90', 'Exits per 90', 'Passes per 90', 'Long passes per 90', 'Forward passes per 90'],
            'CB': ['Fouls suffered per 90', 'Yellow cards per 90', 'Fouls per 90', 'xA per 90', 'Accelerations per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90', 'Total Assists per 90', 'Accurate long passes, %', 'Aerial duels won, %', 'Aerial duels won per 90', 'PAdj Interceptions', 'Shots blocked per 90', 'Defensive duels won, %', 'PAdj Sliding tackles', 'Successful defensive actions per 90'],
            'FB': ['Successful defensive actions per 90', 'PAdj Tackles', 'Defensive duels won, %', 'Shots blocked per 90', 'PAdj Interceptions', 'Aerial duels won per 90', 'Aerial duels won, %', 'Long passes per 90', 'Crosses per 90', 'Crosses to goalie box per 90', 'Assists per 90', 'Progressive passes per 90', 'Progressive runs per 90', 'Dribbles per 90', 'Fouls per 90'],
            'DMF': [
                'Aerial duels won, %', 'PAdj Tackles & Interceptions', 'Progressive passes per 90',
                'Progressive runs per 90', 'Accelerations per 90', 'Successful dribbles, %',
                'Touches in box per 90', 'Shots per 90', 'Goal conversion, %', 'Non-penalty goals per 90',
                'npxG per 90', 'Smart passes per 90', 'Second assists per 90', 'Assists per 90',
                'xA per 90', 'Shot assists per 90', 'Accurate crosses, %', 'Accurate smart passes, %',
                'Accurate long passes, %', 'Accurate short / medium passes, %'
            ],
            'CMF': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Passes, %', 'Long passes, %', 'Crosses, %', 'Smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90'],
            'AMF': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Passes, %', 'Long passes, %', 'Crosses, %', 'Smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90'],
            'W': [
                'Progressive passes per 90',
                'Passes to penalty area per 90',
                'Accurate crosses, %',
                'Touches in box per 90',
                'Goal conversion, %',
                'Non-penalty goals per 90',
                'npxG/shot',
                'npxG per 90',
                'Shots per 90',
                'PAdj Tackles & Interceptions',
                'Defensive duels won, %',
                'Defensive duels per 90',
                'Aerial duels won, %',
                'Aerial duels won per 90',
                'Accelerations per 90',
                'Progressive runs per 90',
                'Successful dribbles per 90',
                'Successful dribbles, %',
                'Shot assists per 90',
                'xA per 90',
                'Assists per 90',
                'Key passes per 90'
            ],
            'ST': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Passes, %', 'Long passes, %', 'Crosses, %', 'Smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90']
        };

        const primaryPosStr = (p['Primary position'] || p['Position Group'] || '').trim();
        const positionMap = {
            'GK': 'GK',
            'CB': 'CB', 'LCB': 'CB', 'RCB': 'CB', 'LCB3': 'CB', 'RCB3': 'CB',
            'LB': 'FB', 'RB': 'FB', 'LWB': 'FB', 'RWB': 'FB', 'LB5': 'FB', 'RB5': 'FB',
            'DMF': 'DMF', 'LDMF': 'DMF', 'RDMF': 'DMF',
            'LCMF': 'CMF', 'RCMF': 'CMF', 'LCMF3': 'CMF', 'RCMF3': 'CMF',
            'AMF': 'AMF', 'LAMF': 'AMF', 'RAMF': 'AMF',
            'LW': 'W', 'RW': 'W', 'LWF': 'W', 'RWF': 'W',
            'CF': 'ST'
        };
        const defaultTemplate = positionMap[primaryPosStr] || 'CMF';
        const defaultRadar = templates[defaultTemplate] || templates['CMF'];

        allMetrics.forEach(m => {
            const label = document.createElement('label');
            label.style.display = 'flex';
            label.style.alignItems = 'center';
            label.style.gap = '8px';
            label.style.cursor = 'pointer';
            
            const cb = document.createElement('input');
            cb.type = 'checkbox';
            cb.value = m;
            cb.className = 'radar-metric-cb';
            if (defaultRadar.includes(m)) cb.checked = true;

            cb.addEventListener('change', drawRadar);

            const span = document.createElement('span');
            span.textContent = m;

            label.appendChild(cb);
            label.appendChild(span);
            radarSelect.appendChild(label);
        });

        // Template button logic
        document.querySelectorAll('#radar-templates button').forEach(btn => {
            btn.addEventListener('click', (e) => {
                // Remove visual selection from all buttons
                document.querySelectorAll('#radar-templates button').forEach(b => {
                    b.style.opacity = '0.5';
                    b.style.transform = 'scale(0.95)';
                });
                // Add visual selection to clicked
                e.target.style.opacity = '1';
                e.target.style.transform = 'scale(1.05)';

                const tpl = e.target.dataset.template;
                const metricsToSelect = templates[tpl];
                if (metricsToSelect) {
                    document.querySelectorAll('.radar-metric-cb').forEach(cb => {
                        cb.checked = metricsToSelect.includes(cb.value);
                    });
                    drawRadar();
                }
            });
        });

        // Initialize state
        document.querySelectorAll('#radar-templates button').forEach(b => {
            b.style.opacity = '0.5';
            b.style.transition = 'all 0.2s';
        });
        const defaultBtn = document.querySelector(`#radar-templates button[data-template="${defaultTemplate}"]`);
        if (defaultBtn) {
            defaultBtn.style.opacity = '1';
            defaultBtn.style.transform = 'scale(1.05)';
        }
        drawRadar();

        // 2. Populate FM Style Attributes Groups
        renderAttributeGrid(false);

        // Toggle Key Metrics
        document.getElementById('key-metrics-toggle').addEventListener('change', (e) => {
            renderAttributeGrid(e.target.checked);
        });
        

        function renderAttributeGrid(highlightKeyMetrics) {
            const container = document.getElementById('attr-list-container');
            container.innerHTML = '';

            let displayMetrics = allMetrics;

            const categorized = {
                'Finalização': [],
                'Criação': [],
                'Distribuição': [],
                'Progressão': [],
                'Duelos': [],
                'Defensiva': [],
                'Disciplina / Faltas': [],
                'Guarda-Redes': [],
                'Outros': []
            };

            const isGK = (p['Primary position'] || p['Position Group'] || '').toUpperCase().includes('GK') || (p['Primary position'] || p['Position Group'] || '').toUpperCase() === 'GOALKEEPER';

            displayMetrics.forEach(m => {
                if (p[m] !== undefined && pcts[m] !== undefined) {
                    const cat = getCategory(m);
                    if (cat === 'Guarda-Redes' && !isGK) return; // Hide GK metrics for outfield players
                    if (isGK && (cat === 'Finalização' || cat === 'Drible')) return; // Hide irrelevant metrics for GKs
                    categorized[cat].push(m);
                }
            });

            // Render each category
            Object.keys(categorized).forEach(cat => {
                const metricsList = categorized[cat];
                if (metricsList.length === 0) return; // Skip empty categories

                const catHeader = document.createElement('h3');
                catHeader.style.marginBottom = '10px';
                catHeader.style.marginTop = '20px';
                catHeader.style.color = 'var(--text-primary)';
                catHeader.style.fontSize = '1.2rem';
                catHeader.style.borderBottom = '1px solid rgba(255,255,255,0.1)';
                catHeader.style.paddingBottom = '5px';
                catHeader.textContent = cat;
                
                const grid = document.createElement('div');
                grid.className = 'fm-attr-grid';

                metricsList.forEach(m => {
                    const pct = Math.round(pcts[m]);
                    let colorClass = 'val-low';
                    let bgClass = 'bg-low';
                    
                    if (pct >= 90) { colorClass = 'val-elite'; bgClass = 'bg-elite'; }
                    else if (pct >= 75) { colorClass = 'val-high'; bgClass = 'bg-high'; }
                    else if (pct >= 25) { colorClass = 'val-med'; bgClass = 'bg-med'; }

                    const rawVal = typeof p[m] === 'number' ? p[m].toFixed(2) : p[m];
                    const isKey = highlightKeyMetrics && defaultRadar.includes(m);
                    const highlightStyle = isKey ? 'border: 2px solid var(--primary-color); border-radius: 6px; padding: 4px; box-shadow: 0 0 8px rgba(59, 130, 246, 0.4);' : '';

                    const html = `
                        <div class="fm-attr-row" style="${highlightStyle}">
                            <div class="fm-attr-header">
                                <span class="fm-attr-name">${m}</span>
                                <span class="fm-attr-val ${colorClass}">${rawVal} <span style="font-size:0.75rem; opacity:0.8;">(${pct}%)</span></span>
                            </div>
                            <div class="fm-bar-bg">
                                <div class="fm-bar-fill ${bgClass}" style="width: ${pct}%"></div>
                            </div>
                        </div>
                    `;
                    grid.insertAdjacentHTML('beforeend', html);
                });

                container.appendChild(catHeader);
                container.appendChild(grid);
            });
        }

    function getCategory(metric) {
        const m = metric.toLowerCase();
        
        // 1. Guarda-Redes (Goalkeeping)
        if (m.includes('conceded') || m.includes('prevented') || m.includes('clean sheet') || m.includes('gk') || m.includes('save') || m.includes('exit') || m.includes('xg against') || m.includes('shots against')) return 'Guarda-Redes';
        
        // 2. Criação (Playmaking, Assists, Final Third Penetration)
        if (m.includes('assist') || m.includes('xa') || m.includes('cross') || m.includes('through') || m.includes('corner') || m.includes('deep completion') || m.includes('smart') || m.includes('third') || m.includes('key pass') || m.includes('penalty area') || m.includes('touch') || m.includes('attacking action')) return 'Criação';
        
        // 3. Progressão (Ball Carrying & Progressive Actions)
        // Evaluated before Distribution so Progressive Passes go here
        if (m.includes('dribble') || m.includes('progressive') || m.includes('accelerat') || m.includes('run') || m.includes('carry')) return 'Progressão';
        
        // 4. Distribuição (Passing & Possession)
        if (m.includes('pass')) return 'Distribuição';
        
        // 5. Defensiva (Defensive Actions)
        // Evaluated before Finalização so 'Shots blocked' goes here instead of Finishing
        if (m.includes('defensive action') || m.includes('tackle') || m.includes('intercept') || m.includes('clearance') || m.includes('block') || m.includes('sliding') || m.includes('pressing') || m.includes('challenge') || m.includes('recover')) return 'Defensiva';
        
        // 6. Finalização (Finishing & Shooting)
        if (m.includes('goal') || m.includes('shot') || m.includes('xg') || m.includes('shooter') || m.includes('head') || m.includes('penalty') || m.includes('penalties') || m.includes('free kick')) return 'Finalização';
        
        // 7. Duelos (Duels & Aerials)
        if (m.includes('duel') || m.includes('aerial') || m.includes('air')) return 'Duelos';
        
        // 8. Disciplina & Faltas (Discipline)
        if (m.includes('foul') || m.includes('yellow') || m.includes('red')) return 'Disciplina / Faltas';
        
        return 'Outros';
    }

    function drawRadar() {
        const checkboxes = document.querySelectorAll('.radar-metric-cb:checked');
        const selectedMetrics = Array.from(checkboxes).map(cb => cb.value);
        
        const grouped = {};
        selectedMetrics.forEach(m => {
            const cat = getCategory(m);
            if (!grouped[cat]) grouped[cat] = [];
            grouped[cat].push(m);
        });

        const radarLabels = [];
        const radarData = [];
        const rawData = [];
        const bgColors = [];
        const borderColors = [];

        Object.keys(grouped).forEach((cat, index) => {
            grouped[cat].forEach(m => {
                let shortName = m
                    .replace(' per 90', '')
                    .replace('PAdj ', '')
                    .replace('Successful', 'Succ.')
                    .replace('defensive actions', 'def. actions')
                    .replace('Defensive', 'Def.')
                    .replace('Progressive', 'Prog.')
                    .replace('Interceptions', 'Intercep.')
                    .replace('conversion', 'conv.')
                    .replace('penalty area', 'box')
                    .replace('Second', '2nd')
                    .replace('Third', '3rd')
                    .replace('Non-penalty', 'np');
                
                let labelFinal = shortName;
                if (shortName.length > 13 && shortName.includes(' ')) {
                    const words = shortName.split(' ');
                    const mid = Math.ceil(words.length / 2);
                    labelFinal = [words.slice(0, mid).join(' '), words.slice(mid).join(' ')];
                }

                radarLabels.push(labelFinal);
                
                const pct = playerPcts[m] || 0;
                radarData.push(pct);
                
                const rawVal = playerData[m];
                rawData.push(typeof rawVal === 'number' ? rawVal.toFixed(2) : rawVal);

                if (pct >= 90) {
                    bgColors.push('rgba(30, 58, 138, 0.8)'); // #1e3a8a
                    borderColors.push('#1e3a8a');
                } else if (pct >= 65) {
                    bgColors.push('rgba(16, 185, 129, 0.6)'); // #10b981
                    borderColors.push('#10b981');
                } else if (pct >= 35) {
                    bgColors.push('rgba(245, 158, 11, 0.6)'); // #f59e0b
                    borderColors.push('#f59e0b');
                } else {
                    bgColors.push('rgba(239, 68, 68, 0.6)'); // #ef4444
                    borderColors.push('#ef4444');
                }
            });

            // Insert empty slice after category
            radarLabels.push(' '.repeat(index + 1));
            radarData.push(0);
            rawData.push(null);
            bgColors.push('rgba(0,0,0,0)');
            borderColors.push('rgba(0,0,0,0)');
        });

        if (radarChartObj) radarChartObj.destroy();
        if (modalRadarChartObj) modalRadarChartObj.destroy();

        // Register datalabels if available
        if (typeof ChartDataLabels !== 'undefined') {
            Chart.register(ChartDataLabels);
        }

        // Small chart (Spider Web Radar)
        const smallChartConfig = {
            type: 'radar',
            data: {
                labels: radarLabels,
                datasets: [{
                    label: 'Percentile',
                    data: radarData,
                    backgroundColor: 'rgba(52, 211, 153, 0.4)',
                    borderColor: 'rgba(52, 211, 153, 1)',
                    pointBackgroundColor: '#fff',
                    pointBorderColor: 'rgba(52, 211, 153, 1)',
                    borderWidth: 2,
                    fill: true
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    r: {
                        angleLines: { color: 'rgba(255, 255, 255, 0.1)' },
                        grid: { color: 'rgba(255, 255, 255, 0.1)' },
                        pointLabels: { color: 'rgba(255, 255, 255, 0.7)', font: { size: 12, family: "'Plus Jakarta Sans', sans-serif" } },
                        ticks: { display: false, min: 0, max: 100 }
                    }
                },
                plugins: {
                    legend: { display: false },
                    datalabels: { display: false } // hide in small chart
                }
            }
        };

        const ctx = document.getElementById('radar-chart').getContext('2d');
        radarChartObj = new Chart(ctx, smallChartConfig);

        // Modal chart (Polar Area Pizza Chart)
        const modalConfig = {
            type: 'polarArea',
            data: {
                labels: radarLabels,
                datasets: [{
                    label: 'Percentile',
                    data: radarData,
                    backgroundColor: bgColors,
                    borderColor: borderColors,
                    borderWidth: 1
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                layout: { padding: 30 },
                scales: {
                    r: {
                        min: -25,
                        max: 100,
                        angleLines: { color: 'rgba(255, 255, 255, 0.2)' },
                        grid: { color: 'rgba(255, 255, 255, 0.1)', circular: true },
                        pointLabels: { 
                            display: true, 
                            centerPointLabels: true,
                            color: '#fff', 
                            font: { size: 13, family: "'Plus Jakarta Sans', sans-serif", weight: 'bold' } 
                        },
                        ticks: { display: false }
                    }
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                if (rawData[context.dataIndex] === null) return '';
                                return ` Pct: ${context.raw} | Value: ${rawData[context.dataIndex]}`;
                            }
                        }
                    },
                    datalabels: {
                        display: function(context) {
                            return rawData[context.dataIndex] !== null;
                        },
                        color: '#fff',
                        anchor: 'end',
                        align: function(context) {
                            return context.dataset.data[context.dataIndex] < 30 ? 'end' : 'start';
                        },
                        offset: function(context) {
                            return context.dataset.data[context.dataIndex] < 30 ? 5 : 15;
                        },
                        backgroundColor: 'rgba(0,0,0,0.6)',
                        borderRadius: 4,
                        font: { size: 14, weight: 'bold' },
                        formatter: function(value, context) {
                            if (rawData[context.dataIndex] === null) return '';
                            return rawData[context.dataIndex];
                        }
                    }
                }
            },
            plugins: [{
                id: 'centerLogoPlugin',
                afterDraw: (chart) => {
                    const r = chart.scales.r;
                    if (r) {
                        const logo = document.getElementById('radar-center-logo');
                        if (logo && logo.style.display !== 'none') {
                            logo.style.left = r.xCenter + 'px';
                            logo.style.top = r.yCenter + 'px';
                        }
                    }
                }
            }]
        };
        
        const modalCtx = document.getElementById('radar-chart-modal').getContext('2d');
        modalRadarChartObj = new Chart(modalCtx, modalConfig);
    }

    } // End of renderPlayer

    // Modal Logic
    const modal = document.getElementById('radar-modal');
    document.getElementById('radar-container-click').addEventListener('click', () => {
        
        document.getElementById('modal-radar-title').textContent = `${document.getElementById('p-name').textContent}`;
        document.getElementById('modal-radar-subtitle').textContent = `(${document.getElementById('p-age').textContent}, ${document.getElementById('p-team').textContent.split('|')[2].trim()}, ${document.getElementById('p-mins').textContent} mins) | ${document.getElementById('p-team').textContent.split('|')[0].trim()}`;
        document.getElementById('modal-radar-value').textContent = `Market Value: ${document.getElementById('p-value').textContent}`;
        
        // Center Logo
        const avatarImg = document.querySelector('#p-avatar img');
        const centerLogo = document.getElementById('radar-center-logo');
        if (avatarImg) {
            centerLogo.src = avatarImg.src;
            centerLogo.style.display = 'block';
        } else {
            centerLogo.style.display = 'none';
        }
        
        modal.style.display = 'flex';
    });

    document.getElementById('close-modal').addEventListener('click', () => {
        modal.style.display = 'none';
    });

    // Close on outside click
    modal.addEventListener('click', (e) => {
        if (e.target === modal) modal.style.display = 'none';
    });

    // Download Button
    document.getElementById('download-radar').addEventListener('click', () => {
        const link = document.createElement('a');
        link.download = `${document.getElementById('p-name').textContent.replace(/\s+/g, '_')}_radar.png`;
        link.href = document.getElementById('radar-chart-modal').toDataURL('image/png', 1.0);
        link.click();
    });
});
