function setSafeImage(imgElement, url) {
    if (!imgElement) return;
    if (!url) { imgElement.src = ''; return; }
    if (url.includes('transfermarkt')) imgElement.referrerPolicy = 'no-referrer';
    else imgElement.referrerPolicy = 'no-referrer-when-downgrade';
    imgElement.src = url;
}
const searchInput = document.getElementById('player-search');
const searchDropdown = document.getElementById('search-dropdown');
let currentReportData = null;
let searchTimeout = null;
let quadrantChartInstance = null;
let currentWyscoutId = null;
let currentTeam = null;
let currentSeason = null;
let modalRadarInstance = null;
let currentRadarTemplate = null;

// Handle search input
searchInput.addEventListener('input', (e) => {
    const q = e.target.value.trim();
    if (q.length < 2) {
        searchDropdown.innerHTML = '';
        searchDropdown.classList.add('hidden');
        return;
    }

    if (searchTimeout) clearTimeout(searchTimeout);

    searchTimeout = setTimeout(async () => {
        try {
            searchDropdown.innerHTML = '<div style="padding: 15px; text-align: center; color: var(--text-muted)">A pesquisar...</div>';
            searchDropdown.classList.remove('hidden');
            
            const res = await fetch(`/api/report/search?q=${encodeURIComponent(q)}`);
            if (res.ok) {
                const data = await res.json();
                renderDropdown(data.results);
            } else {
                searchDropdown.innerHTML = `<div style="padding: 15px; text-align: center; color: var(--danger)">Erro HTTP ${res.status}</div>`;
            }
        } catch (e) {
            console.error('Search error:', e);
            searchDropdown.innerHTML = `<div style="padding: 15px; text-align: center; color: var(--danger)">Erro de ligação: ${e.message}</div>`;
        }
    }, 500);
});

let currentInsightsData = null;
const currentInsightsTiers = [
    { key: 'excellent', title: '👑 Excellent (Top 20%)', color: '#0ea5e9', bg: 'rgba(14, 165, 233, 0.1)' },
    { key: 'above_avg', title: '🟢 Above Average', color: '#10b981', bg: 'rgba(16, 185, 129, 0.1)' },
    { key: 'average', title: '⚪ Average', color: '#94a3b8', bg: 'rgba(148, 163, 184, 0.1)' },
    { key: 'below_avg', title: '🟠 Below Average', color: '#f59e0b', bg: 'rgba(245, 158, 11, 0.1)' },
    { key: 'weak', title: '🔴 Weak (Bottom 20%)', color: '#ef4444', bg: 'rgba(239, 68, 68, 0.1)' }
];

document.addEventListener('DOMContentLoaded', () => {
    const urlParams = new URLSearchParams(window.location.search);
    const idParam = urlParams.get('id');
    const teamParam = urlParams.get('team');
    const seasonParam = urlParams.get('season');

    if (idParam) {
        generateReport(parseInt(idParam), null, teamParam, seasonParam);
    }

    const toggle = document.getElementById('insights-toggle');
    if (toggle) toggle.addEventListener('change', renderInsights);
    
    // Radar Context Toggles
    const toggleTop5 = document.getElementById('toggle-top5');
    const toggleAvg = document.getElementById('toggle-avg');
    // They don't redraw the small radar anymore. They are read by the modal when it opens.
});

// Close dropdown when clicking outside
document.addEventListener('click', (e) => {
    if (!searchInput.contains(e.target) && !searchDropdown.contains(e.target)) {
        searchDropdown.classList.add('hidden');
    }
});

const minMinutesInput = document.getElementById('min-minutes-input');
if (minMinutesInput) {
    minMinutesInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && currentWyscoutId) {
            const currentPosGroup = document.getElementById('pos-group-select') ? document.getElementById('pos-group-select').value : currentReportData.pos_group;
            generateReport(currentWyscoutId, currentPosGroup, null);
        }
    });
}

function renderDropdown(results) {
    searchDropdown.innerHTML = '';
    if (results.length === 0) {
        searchDropdown.innerHTML = '<div style="padding: 15px; text-align: center; color: var(--text-muted)">No players found.</div>';
    } else {
        results.forEach(p => {
            const item = document.createElement('div');
            item.className = 'search-item';
            item.innerHTML = `
                <img src="${p.image || ''}" ${p.image && p.image.includes('transfermarkt') ? 'referrerpolicy="no-referrer"' : ''} onerror="this.src='data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI1MCIgaGVpZ2h0PSI1MCI+PHJlY3Qgd2lkdGg9IjUwIiBoZWlnaHQ9IjUwIiBmaWxsPSIjMzMzIi8+PC9zdmc+'" alt="">
                <div class="search-item-info">
                    <span class="search-item-name">${p.name}</span>
                    <span class="search-item-team">${p.team || 'Unknown'} (${p.season || 'N/A'}) | Age: ${p.age} | ${p.position}</span>
                </div>
            `;
            item.addEventListener('click', () => {
                searchInput.value = p.name;
                searchDropdown.classList.add('hidden');
                generateReport(p.id, null, p.team, p.season);
            });
            searchDropdown.appendChild(item);
        });
    }
    searchDropdown.classList.remove('hidden');
}

async function generateReport(wyscout_id, pos_group = null, team = null, season = null) {
    currentWyscoutId = wyscout_id;
    currentTeam = team;
    currentSeason = season;
    currentRadarTemplate = null; // Reset radar template for new player
    document.getElementById('empty-state').style.display = 'none';
    document.getElementById('report-container').style.display = 'none';
    
    const loadingState = document.createElement('div');
    loadingState.id = 'loading-state';
    loadingState.innerHTML = '<h2 style="text-align: center; color: var(--accent-secondary); margin-top: 100px;">Analyzing Advanced Intel...</h2>';
    document.querySelector('.main-content').appendChild(loadingState);

    try {
        const minMinutesInput = document.getElementById('min-minutes-input');
        const minMinutesVal = minMinutesInput ? parseInt(minMinutesInput.value) : null;

        const res = await fetch('/api/report/generate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ 
                wyscout_id: wyscout_id, 
                pos_group: pos_group,
                team: team,
                season: season,
                min_minutes: minMinutesVal
            })
        });

        if (res.ok) {
            const data = await res.json();
            
            // Build filter pills based on available templates
            allTemplates = Object.keys(data.archetypes);
            activeTemplates = [...allTemplates];
            buildTemplateCheckboxes(data);

            renderReport(data);
        } else {
            const err = await res.json();
            alert(`Failed to generate report: ${err.detail || 'Unknown error'}`);
            document.getElementById('empty-state').style.display = 'block';
        }
    } catch (e) {
        alert('Network error.');
        console.error(e);
        document.getElementById('empty-state').style.display = 'block';
    } finally {
        const loading = document.getElementById('loading-state');
        if (loading) loading.remove();
    }
}

function getColor(score) {
    if (score >= 80) return 'var(--success)';
    if (score >= 60) return 'var(--accent-secondary)';
    if (score >= 40) return 'var(--warning)';
    return 'var(--danger)';
}

function renderReport(data) {
    try {
    currentReportData = data;
    document.getElementById('report-container').style.display = 'block';

    // Header
    const p = data.player;
    const logoUrl = `/api/data/logo/${encodeURIComponent(p.team || p.Team || '')}?comp=${encodeURIComponent(p.competition || p.Competition || '')}`;
    setSafeImage(document.getElementById('r-img'), logoUrl);
    document.getElementById('r-name').textContent = p.name;
    document.getElementById('r-archetype').textContent = data.primary_archetype;
    document.getElementById('r-posgroup').textContent = data.pos_group + ' Pool';
    
    // Ensure globals are set accurately based on actual data rendered
    currentTeam = p.team || p.Team;
    currentSeason = p.season || p.Season;
    
    // Check shortlist status now that we have accurate info
    checkShortlistStatus();
    
    let warningHtml = '';
    if (p.minutes_played && data.min_minutes && p.minutes_played < data.min_minutes) {
        warningHtml += ` <span style="color: var(--warning); font-size: 0.9em; margin-left: 5px; background: rgba(255, 165, 0, 0.1); padding: 2px 6px; border-radius: 4px;" title="Player minutes below pool minimum">⚠️ Insufficient Mins</span>`;
    }
    
    let poolHtml = `${data.pool_size || 0} players`;
    if (data.pool_type === "Global") {
        poolHtml += ` <span style="color: var(--danger); font-size: 0.9em; margin-left: 5px; background: rgba(255, 0, 0, 0.1); padding: 2px 6px; border-radius: 4px;" title="Fell back to Global Pool due to insufficient players in league">⚠️ Global Pool Fallback</span>`;
    } else if (data.pool_type === "League") {
        poolHtml += ` <span style="color: var(--success); font-size: 0.9em; margin-left: 5px; background: rgba(0, 255, 0, 0.1); padding: 2px 6px; border-radius: 4px;">🎯 League Pool</span>`;
    }

    document.getElementById('r-details').innerHTML = `ID: ${currentWyscoutId || '-'} | ${p.age || '-'} y/o | ${p.minutes_played || '-'} mins${warningHtml} | ${p.team || 'Unknown Team'} | ${p.position || '-'} &bull; Evaluated as ${data.pos_group || ''} | ${poolHtml} | Min. ${data.min_minutes || 0} mins`;

    // PDF Print Cover
    const pdfBtn = document.getElementById('pdf-btn');
    if (pdfBtn) {
        // pdfBtn.style.display = 'flex'; // Ocultado conforme pedido
    }
    const pName = document.getElementById('p-name');
    if (pName) pName.textContent = p.name;
    const pSub = document.getElementById('p-sub');
    if (pSub) pSub.textContent = `${p.team || 'Unknown Team'} - ${data.primary_archetype}`;
    const pImg = document.getElementById('p-img');
    if (pImg) setSafeImage(pImg, p.image);

    // Render Positional Tabs
    const posTabsContainer = document.getElementById('pos-tabs');
    if (posTabsContainer) {
        posTabsContainer.innerHTML = '';
        if (data.available_pos_groups && data.available_pos_groups.length > 1) {
            const selectContainer = document.createElement('div');
            selectContainer.style.display = 'flex';
            selectContainer.style.alignItems = 'center';
            selectContainer.style.gap = '8px';

            const label = document.createElement('span');
            label.textContent = 'Evaluate as:';
            label.style.fontSize = '0.85rem';
            label.style.color = 'var(--text-muted)';
            
            const select = document.createElement('select');
            select.style.padding = '6px 12px';
            select.style.borderRadius = '6px';
            select.style.border = '1px solid var(--border-color)';
            select.style.background = 'rgba(0,0,0,0.3)';
            select.style.color = '#fff';
            select.style.cursor = 'pointer';
            select.style.fontSize = '0.85rem';
            select.style.outline = 'none';
            
            let addedSeparator = false;
            data.available_pos_groups.forEach(group => {
                if (group.includes('+') && !addedSeparator) {
                    const sep = document.createElement('option');
                    sep.disabled = true;
                    sep.textContent = '───────────────';
                    select.appendChild(sep);
                    addedSeparator = true;
                }
                const opt = document.createElement('option');
                opt.value = group;
                opt.textContent = group;
                if (group === data.pos_group) opt.selected = true;
                select.appendChild(opt);
            });
            
            select.addEventListener('change', (e) => {
                generateReport(currentWyscoutId, e.target.value, p.team);
            });
            
            selectContainer.appendChild(label);
            selectContainer.appendChild(select);
            posTabsContainer.appendChild(selectContainer);
        }
    }
    // Render Team Tabs
    const teamTabsContainer = document.getElementById('team-tabs');
    if (teamTabsContainer) {
        teamTabsContainer.innerHTML = '';
        if (data.available_teams && data.available_teams.length > 1) {
            data.available_teams.forEach(team => {
                const btn = document.createElement('button');
                btn.textContent = team;
                btn.style.padding = '6px 12px';
                btn.style.borderRadius = '20px';
                btn.style.border = '1px solid var(--border-color)';
                btn.style.background = team === p.team ? '#eab308' : 'rgba(255,255,255,0.05)';
                btn.style.color = team === p.team ? '#000' : '#fff';
                btn.style.cursor = 'pointer';
                btn.style.fontSize = '0.8rem';
                btn.style.fontWeight = team === p.team ? 'bold' : 'normal';
                
                if (team !== p.team) {
                    btn.onmouseover = () => btn.style.background = 'rgba(255,255,255,0.1)';
                    btn.onmouseout = () => btn.style.background = 'rgba(255,255,255,0.05)';
                    btn.onclick = () => {
                        generateReport(currentWyscoutId, data.pos_group, team);
                    };
                }
                teamTabsContainer.appendChild(btn);
            });
        }
    }
    
    // Render Season Tabs
    const seasonTabsContainer = document.getElementById('season-tabs');
    if (seasonTabsContainer) {
        seasonTabsContainer.innerHTML = '';
        if (data.available_seasons && data.available_seasons.length > 1) {
            data.available_seasons.forEach(season => {
                const btn = document.createElement('button');
                btn.textContent = season;
                btn.style.padding = '6px 12px';
                btn.style.borderRadius = '20px';
                btn.style.border = '1px solid var(--border-color)';
                btn.style.background = season === currentSeason ? '#eab308' : 'rgba(255,255,255,0.05)';
                btn.style.color = season === currentSeason ? '#000' : '#fff';
                btn.style.cursor = 'pointer';
                btn.style.fontSize = '0.8rem';
                btn.style.fontWeight = season === currentSeason ? 'bold' : 'normal';
                
                if (season !== currentSeason) {
                    btn.onmouseover = () => btn.style.background = 'rgba(255,255,255,0.1)';
                    btn.onmouseout = () => btn.style.background = 'rgba(255,255,255,0.05)';
                    btn.onclick = () => {
                        generateReport(currentWyscoutId, data.pos_group, currentTeam, season);
                    };
                }
                seasonTabsContainer.appendChild(btn);
            });
        }
    }
    
    // Fetch Live TM Data for Market Value & Contract (DO NOT overwrite logo as per user request for historical accuracy)
    const tmInfo = document.getElementById('r-tm-info');
    if (tmInfo) {
        tmInfo.textContent = 'Loading live market data...';
        const cacheBuster = new Date().getTime();
        let liveDataUrl = `/api/datascouting/player/${currentWyscoutId}/live_data?_t=${cacheBuster}`;
        if (p.team) {
            liveDataUrl += `&team=${encodeURIComponent(p.team)}`;
        }
        fetch(liveDataUrl)
            .then(r => r.json())
            .then(liveData => {
                let textParts = [];
                
                // Format Market Value
                let mv = liveData.market_value || p['Market value'] || null;
                if (mv) {
                    if (typeof mv === 'number') {
                        if (mv >= 1000000) mv = `€${(mv/1000000).toFixed(1)}M`;
                        else if (mv >= 1000) mv = `€${(mv/1000).toFixed(0)}K`;
                        else mv = `€${mv}`;
                    }
                    textParts.push(`Market Value: ${mv}`);
                }
                
                // Contract Expiry
                let ce = liveData.contract_expires || p['Contract expires'] || null;
                if (ce) {
                    textParts.push(`Contract Expires: ${ce}`);
                }
                
                tmInfo.textContent = textParts.join(' | ');
            })
            .catch(err => {
                console.error("Error fetching live TM data", err);
                tmInfo.textContent = '';
            });
    }

    // Badges
    const badgesContainer = document.getElementById('r-badges');
    badgesContainer.innerHTML = '';
    if (data.badges) {
        data.badges.forEach(b => {
            badgesContainer.innerHTML += `<span class="specialist-badge">${b}</span>`;
        });
    }

    // Availability
    const av = data.availability;
    document.getElementById('r-age').textContent = Math.round(av.age) || '-';
    document.getElementById('r-height').textContent = Math.round(av.height) || '-';
    document.getElementById('r-weight').textContent = Math.round(av.weight) || '-';
    document.getElementById('r-mins').textContent = `${av.minutes} mins / ${av.matches} matches`;
    
    const sVal = document.getElementById('r-starter-val');
    const sLabel = document.getElementById('r-starter-label');
    sVal.textContent = Math.round(av.starter_index) + '%';
    if (av.starter_index > 80) {
        sVal.style.color = 'var(--success)';
        sLabel.style.color = 'var(--success)';
        sLabel.textContent = 'Undisputed Starter';
    } else if (av.starter_index > 40) {
        sVal.style.color = 'var(--accent-secondary)';
        sLabel.style.color = 'var(--accent-secondary)';
        sLabel.textContent = 'Rotation Player';
    } else {
        sVal.style.color = 'var(--warning)';
        sLabel.style.color = 'var(--warning)';
        sLabel.textContent = 'Impact Sub / Fringe';
    }

    // Archetype Bars
    const barsContainer = document.getElementById('archetype-bars');
    currentReportData = data;
    
    const templates = Object.keys(data.archetypes);
    const templatesChanged = JSON.stringify(templates.sort()) !== JSON.stringify(allTemplates.sort());
    
    if (templatesChanged) {
        allTemplates = [...templates];
        activeTemplates = [...templates];
        buildTemplateCheckboxes(data);
    }
    
    renderArchetypesAndQuadrants(data);
    
    // Outliers
    const outliersContainer = document.getElementById('r-outliers');
    outliersContainer.innerHTML = '';
    if (data.outliers.length === 0) {
        outliersContainer.innerHTML = '<div style="color: var(--text-muted)">No extreme statistical anomalies (Z > 2.0) found for this player compared to other ' + data.pos_group + 's.</div>';
    } else {
        data.outliers.forEach(o => {
            outliersContainer.innerHTML += `
                <div class="outlier-item">
                    <div class="outlier-metric">${o.metric}</div>
                    <div class="outlier-stats">
                        <span>Val: ${o.val.toFixed(2)}</span>
                        <span>Pct: ${o.pct.toFixed(1)}%</span>
                        <span class="z-score">Z: +${o.z.toFixed(2)}</span>
                    </div>
                </div>
            `;
        });
    }

    // Quadrants
    initInteractiveQuadrants(data);

    // Insights
    currentInsightsData = data.insights;
    renderInsights();

        
    } catch (err) {
        alert('JS Error: ' + err.message + ' at ' + err.stack);
        console.error(err);
    }
}

function renderInsights() {
    const insightsContainer = document.getElementById('r-insights');
    if (!insightsContainer || !currentInsightsData) return;
    
    insightsContainer.innerHTML = '';
    insightsContainer.style.display = 'flex';
    insightsContainer.style.flexDirection = 'column';
    insightsContainer.style.gap = '15px';
    
    const mode = document.getElementById('insights-toggle') ? document.getElementById('insights-toggle').value : 'labels';

    currentInsightsTiers.forEach(t => {
        const skills = currentInsightsData[t.key];
        if (skills && skills.length > 0) {
            let html = `
                <div>
                    <div style="font-size: 0.85rem; font-weight: 600; color: ${t.color}; margin-bottom: 8px;">
                        ${t.title}
                    </div>
                    <div style="display: flex; flex-wrap: wrap; gap: 10px; margin-top: 10px;">
            `;
            
            skills.forEach(s => {
                let displayText = '';
                let displayVal = '';
                if (mode === 'labels') {
                    displayText = s.label || s.name || s.metric_name; 
                    displayVal = s.pct ? `${Math.round(s.pct)}%` : '';
                } else if (mode === 'raw') {
                    displayText = s.metric_name || s.name || s.label;
                    displayVal = s.raw_val !== undefined ? Number(s.raw_val).toFixed(2) : '-';
                } else if (mode === 'composite') {
                    displayText = s.metric_name || s.name || s.label;
                    displayVal = s.pct ? `${Math.round(s.pct)}%` : '';
                }
                
                html += `
                    <div style="background: ${t.bg}; border: 1px solid ${t.color}40; color: #f8fafc; padding: 4px 10px; border-radius: 6px; font-size: 0.8rem; display: flex; align-items: center; gap: 6px;">
                        <span>${displayText}</span>
                        <span style="color: ${t.color}; font-weight: bold; font-size: 0.75rem;">${displayVal}</span>
                    </div>
                `;
            });
            
            html += `</div></div>`;
            insightsContainer.innerHTML += html;
        }
    });
}
function initInteractiveQuadrants(data) {
    currentAllMetrics = data.all_metrics;
    const xSelect = document.getElementById('quad-x-axis');
    const ySelect = document.getElementById('quad-y-axis');
    
    if (!xSelect || !ySelect || !currentAllMetrics) return;
    
    xSelect.innerHTML = '';
    ySelect.innerHTML = '';
    
    const metrics = Object.keys(currentAllMetrics).sort();
    
    metrics.forEach(m => {
        xSelect.innerHTML += `<option value="${m}">${m}</option>`;
        ySelect.innerHTML += `<option value="${m}">${m}</option>`;
    });
    
    // Set dynamic defaults based on primary archetype using backend template_quadrants
    let defaultX = null;
    let defaultY = null;
    
    // First try to use the backend's automatically calculated top 2 weighted metrics for the primary archetype
    if (data.template_quadrants && data.primary_archetype && data.template_quadrants[data.primary_archetype]) {
        defaultX = data.template_quadrants[data.primary_archetype].x.name;
        defaultY = data.template_quadrants[data.primary_archetype].y.name;
    } else {
        // Fallback explicit defaults for tactical identities just in case
        if (data.primary_archetype === "Control Index") {
            defaultX = 'PAdj Interceptions'; defaultY = 'Defensive duels won, %';
        } else if (data.primary_archetype === "Transition Index") {
            defaultX = 'PAdj Interceptions'; defaultY = 'Progressive runs per 90';
        } else if (data.primary_archetype === "Ball-Playing Index") {
            defaultX = 'Progressive passes per 90'; defaultY = 'Accurate forward passes, %';
        } else if (data.primary_archetype === "Anchor Index") {
            defaultX = 'Forward passes per 90'; defaultY = 'Successful dribbles, %';
        }
    }
    
    if (defaultX && metrics.includes(defaultX)) {
        xSelect.value = defaultX;
    } else if (metrics.includes('xG per 90')) {
        xSelect.value = 'xG per 90';
    }
    
    if (defaultY && metrics.includes(defaultY)) {
        ySelect.value = defaultY;
    } else if (metrics.includes('Goals per 90')) {
        ySelect.value = 'Goals per 90';
    }
    
    xSelect.addEventListener('change', () => updateQuadrantChart(data.player.name));
    ySelect.addEventListener('change', () => updateQuadrantChart(data.player.name));
    
    updateQuadrantChart(data.player.name);
}

function updateQuadrantChart(playerName) {
    const xSelect = document.getElementById('quad-x-axis');
    const ySelect = document.getElementById('quad-y-axis');
    if (!xSelect || !ySelect || !currentAllMetrics) return;
    
    const xMetric = xSelect.value;
    const yMetric = ySelect.value;
    
    const xData = currentAllMetrics[xMetric];
    const yData = currentAllMetrics[yMetric];
    
    if (!xData || !yData) return;
    
    const xVal = xData.pct;
    const yVal = yData.pct;
    const bgLabels = ["Low", "High X / Low Y", "Low X / High Y", "Elite"];

    const titleEl = document.getElementById('r-quad-type');
    if (titleEl) titleEl.style.display = 'none';
    
    const ctx = document.getElementById('quadrantChart').getContext('2d');
    
    if (quadrantChartInstance) {
        quadrantChartInstance.destroy();
    }
    
    quadrantChartInstance = new Chart(ctx, {
        type: 'scatter',
        data: {
            datasets: [{
                label: playerName,
                data: [{x: xVal, y: yVal}],
                backgroundColor: '#38bdf8',
                borderColor: '#ffffff',
                borderWidth: 2,
                pointRadius: 8,
                pointHoverRadius: 10
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    min: 0,
                    max: 100,
                    title: { display: true, text: `${xMetric} (Percentile)`, color: '#94a3b8' },
                    grid: { color: 'rgba(255,255,255,0.05)' },
                    ticks: { color: '#64748b' }
                },
                y: {
                    min: 0,
                    max: 100,
                    title: { display: true, text: `${yMetric} (Percentile)`, color: '#94a3b8' },
                    grid: { color: 'rgba(255,255,255,0.05)' },
                    ticks: { color: '#64748b' }
                }
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => `${playerName}: X=${ctx.raw.x.toFixed(1)}%, Y=${ctx.raw.y.toFixed(1)}%`
                    }
                }
            }
        },
        plugins: [{
            id: 'quadrants',
            beforeDraw(chart, args, options) {
                const {ctx, chartArea: {left, top, right, bottom}, scales: {x, y}} = chart;
                const midX = x.getPixelForValue(50);
                const midY = y.getPixelForValue(50);
                
                ctx.save();
                
                ctx.fillStyle = 'rgba(239, 68, 68, 0.05)'; 
                ctx.fillRect(left, midY, midX - left, bottom - midY);
                
                ctx.fillStyle = 'rgba(245, 158, 11, 0.05)'; 
                ctx.fillRect(midX, midY, right - midX, bottom - midY);
                
                ctx.fillStyle = 'rgba(56, 189, 248, 0.05)'; 
                ctx.fillRect(left, top, midX - left, midY - top);
                
                ctx.fillStyle = 'rgba(16, 185, 129, 0.05)'; 
                ctx.fillRect(midX, top, right - midX, midY - top);

                ctx.beginPath();
                ctx.strokeStyle = 'rgba(255, 255, 255, 0.2)';
                ctx.lineWidth = 1;
                ctx.setLineDash([5, 5]);
                ctx.moveTo(midX, top); ctx.lineTo(midX, bottom);
                ctx.moveTo(left, midY); ctx.lineTo(right, midY);
                ctx.stroke();
                
                ctx.fillStyle = 'rgba(255,255,255,0.3)';
                ctx.font = '13px Inter';
                ctx.textAlign = 'center';
                ctx.textBaseline = 'middle';
                
                ctx.fillText(bgLabels[0], left + (midX-left)/2, midY + (bottom-midY)/2);
                ctx.fillText(bgLabels[1], midX + (right-midX)/2, midY + (bottom-midY)/2);
                ctx.fillText(bgLabels[2], left + (midX-left)/2, top + (midY-top)/2);
                ctx.fillText(bgLabels[3], midX + (right-midX)/2, top + (midY-top)/2);

                ctx.restore();
            }
        }]
    });
}



let allTemplates = [];
let activeTemplates = [];



function buildTemplateCheckboxes(data) {
    const container = document.getElementById('template-checkboxes');
    document.getElementById('template-filter-container').style.display = 'block';
    container.innerHTML = '';
    
    // Style container for pills
    container.style.flexDirection = 'row';
    container.style.flexWrap = 'wrap';
    container.style.background = 'transparent';
    container.style.padding = '0';
    container.style.gap = '8px';
    
    allTemplates.forEach(arch => {
        const isActive = activeTemplates.includes(arch);
        
        const pill = document.createElement('div');
        pill.style.padding = '6px 12px';
        pill.style.borderRadius = '20px';
        pill.style.fontSize = '0.8rem';
        pill.style.fontWeight = '500';
        pill.style.cursor = 'pointer';
        pill.style.transition = 'all 0.2s';
        pill.style.userSelect = 'none';
        
        if (isActive) {
            pill.style.background = 'rgba(14, 165, 233, 0.2)';
            pill.style.border = '1px solid var(--accent-secondary)';
            pill.style.color = 'white';
        } else {
            pill.style.background = 'rgba(255,255,255,0.05)';
            pill.style.border = '1px solid rgba(255,255,255,0.1)';
            pill.style.color = 'var(--text-muted)';
        }
        
        pill.onmouseover = () => { if(!isActive) pill.style.background = 'rgba(255,255,255,0.1)'; };
        pill.onmouseout = () => { if(!isActive) pill.style.background = 'rgba(255,255,255,0.05)'; };
        
        pill.onclick = () => {
            if (!isActive) {
                activeTemplates.push(arch);
            } else {
                activeTemplates = activeTemplates.filter(t => t !== arch);
            }
            if (currentReportData) renderArchetypesAndQuadrants(currentReportData);
            buildTemplateCheckboxes(data); // Re-render pills to update their styling
        };
        
        pill.textContent = arch;
        container.appendChild(pill);
    });
}

document.getElementById('select-all-templates').onclick = () => {
    if (activeTemplates.length === allTemplates.length) {
        activeTemplates = [];
    } else {
        activeTemplates = [...allTemplates];
    }
    if (currentReportData) {
        buildTemplateCheckboxes(currentReportData);
        renderArchetypesAndQuadrants(currentReportData);
    }
};


document.addEventListener('DOMContentLoaded', async () => {
    const params = new URLSearchParams(window.location.search);
    const searchQuery = params.get('search');
    const searchId = params.get('id');
    const team = params.get('team');
    const season = params.get('season');
    
    if (searchId) {
        // Redundant call, but we add season just in case this one wins the race
        generateReport(parseInt(searchId), null, team, season);
    } else if (searchQuery) {
        const searchInput = document.getElementById('player-search');
        if(searchInput) searchInput.value = searchQuery;
        try {
            const res = await fetch('/api/report/search?q=' + encodeURIComponent(searchQuery));
            if (res.ok) {
                const data = await res.json();
                if (data.results && data.results.length > 0) {
                    const exactMatch = data.results.find(p => p.name.toLowerCase() === searchQuery.toLowerCase());
                    const target = exactMatch || data.results[0];
                    generateReport(target.id, null, target.team);
                }
            }
        } catch(e) { console.error('Auto-search failed', e); }
    }
});

// FULL STATS TOGGLE LOGIC
document.getElementById('toggle-stats-btn')?.addEventListener('click', (e) => {
    const mainGrid = document.getElementById('main-report-grid');
    const fullStats = document.getElementById('full-stats-container');
    const btn = e.target;
    
    if (fullStats.style.display === 'none') {
        mainGrid.style.display = 'none';
        fullStats.style.display = 'flex';
        btn.textContent = 'Back to Report View';
        btn.style.background = 'rgba(239, 68, 68, 0.15)';
        btn.style.borderColor = '#ef4444';
        btn.style.color = '#fca5a5';
        renderFullStats(currentReportData);
    } else {
        mainGrid.style.display = 'grid';
        fullStats.style.display = 'none';
        btn.textContent = 'View Full Player Card';
        btn.style.background = 'rgba(56, 189, 248, 0.15)';
        btn.style.borderColor = 'var(--accent-secondary)';
        btn.style.color = 'var(--text-primary)';
    }
});

let reportRadarInstance = null;

function renderArchetypesAndQuadrants(data) {
    // Original archetype logic
    const sortedArchs = Object.entries(data.archetypes)
        .filter(([arch, _]) => activeTemplates.includes(arch))
        .sort((a,b) => b[1] - a[1]);
        
    const badgesContainer = document.getElementById('r-badges');
    badgesContainer.innerHTML = '';
    
    if (sortedArchs.length > 0) {
        document.getElementById('r-archetype').textContent = sortedArchs[0][0];
    } else {
        document.getElementById('r-archetype').textContent = 'No Template Selected';
    }

    const barsContainer = document.getElementById('archetype-bars');
    barsContainer.innerHTML = '';
    
    if (sortedArchs.length === 0) {
        barsContainer.innerHTML = '<div style="color: var(--text-muted)">Please select at least one template from the sidebar filter.</div>';
        const ctx = document.getElementById('quadrantChart').getContext('2d');
        if (quadrantChartInstance) quadrantChartInstance.destroy();
        return;
    }
    
    let similarityHtml = `
        <select id="similarity-dropdown" style="width: 100%; margin-bottom: 25px; background: rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.1); color: var(--text-primary); padding: 12px 15px; border-radius: 8px; outline: none; font-family: 'Inter', sans-serif; cursor: pointer; font-size: 1rem;">
    `;
    
    sortedArchs.forEach(([arch, score]) => {
        similarityHtml += `<option value="${arch}" style="background: #1a1a2e; color: #fff;">${arch} - ${score.toFixed(1)}% Match</option>`;
    });
    
    similarityHtml += `</select><div id="active-sim-bar"></div>`;
    barsContainer.innerHTML = similarityHtml;

    const activeBarContainer = document.getElementById('active-sim-bar');
    const simDropdown = document.getElementById('similarity-dropdown');

    function renderActiveBar(archName) {
        const score = data.archetypes[archName] || 0;
        activeBarContainer.innerHTML = `
            <div class="bar-container" style="background: rgba(0,0,0,0.3); border-radius: 20px; overflow: hidden; height: 12px; margin-top: 10px;">
                <div class="bar-fill" style="background: var(--warning); height: 100%; border-radius: 20px; width: ${score}%;"></div>
            </div>
            <div style="display: flex; justify-content: space-between; margin-top: 5px; font-size: 0.85rem; font-weight: 600;">
                <span style="color: var(--text-primary)">${archName}</span>
                <span style="color: var(--warning)">${score.toFixed(1)}% Match</span>
            </div>
        `;
    }

    if (sortedArchs.length > 0) {
        renderActiveBar(sortedArchs[0][0]);
    }

    simDropdown.onchange = (e) => {
        const selectedArch = e.target.value;
        renderActiveBar(selectedArch);
    };

    // Render Radar Chart
    drawReportRadar(data);
}

// Radar templates (shared between drawReportRadar and modal)
const RADAR_TEMPLATES = {
    'GK': ['Conceded goals per 90', 'Shots against per 90', 'Save, %', 'Prevented goals per 90', 'Exits per 90', 'Passes per 90', 'Long passes per 90', 'Forward passes per 90'],
    'CB': ['Successful defensive actions per 90', 'Aerial duels won per 90', 'Aerial duels won, %', 'Defensive duels won, %', 'PAdj Interceptions', 'PAdj Sliding tackles', 'Shots blocked per 90', 'Fouls per 90', 'Accurate passes, %', 'Progressive passes per 90', 'Passes to final third per 90', 'Forward passes per 90', 'Accurate long passes, %', 'Progressive runs per 90'],
    'FB': ['Successful defensive actions per 90', 'PAdj Sliding tackles', 'Defensive duels won, %', 'Shots blocked per 90', 'PAdj Interceptions', 'Aerial duels won per 90', 'Aerial duels won, %', 'Long passes per 90', 'Crosses per 90', 'Crosses to goalie box per 90', 'Assists per 90', 'Progressive passes per 90', 'Progressive runs per 90', 'Dribbles per 90', 'Fouls per 90'],
    'DMF': ['Successful defensive actions per 90', 'Defensive duels won, %', 'PAdj Interceptions', 'PAdj Sliding tackles', 'Aerial duels won per 90', 'Aerial duels won, %', 'Shots blocked per 90', 'Fouls suffered per 90', 'Fouls per 90', 'Yellow cards per 90', 'Passes per 90', 'Accurate passes, %', 'Forward passes per 90', 'Progressive passes per 90', 'Accurate long passes, %', 'Accurate short / medium passes, %', 'Progressive runs per 90', 'm_dribbling_index'],
    'CMF': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Accurate passes, %', 'Accurate long passes, %', 'Accurate crosses, %', 'Accurate smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90'],
    'AMF': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Accurate passes, %', 'Accurate long passes, %', 'Accurate crosses, %', 'Accurate smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90'],
    'W': ['Successful defensive actions per 90', 'Defensive duels won, %', 'PAdj Interceptions',
        'Progressive passes per 90', 'Passes to penalty area per 90', 'Accurate crosses, %',
        'Touches in box per 90', 'Goal conversion, %', 'Non-penalty goals per 90',
        'Defensive duels won, %', 'Defensive duels per 90', 'Aerial duels won, %',
        'Successful dribbles per 90', 'Successful dribbles, %', 'Shot assists per 90',
        'xA per 90', 'Assists per 90', 'Key passes per 90'],
    'ST': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Accurate passes, %', 'Accurate long passes, %', 'Accurate crosses, %', 'Accurate smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90']
};

const RADAR_POS_MAP = {
    'Goalkeeper': 'GK',
    'Center Back': 'CB',
    'Fullback': 'FB',
    'Fullback/Wingback': 'FB',
    'Defensive Midfielder': 'DMF',
    'Central Midfielder': 'CMF',
    'Attacking Midfielder': 'AMF',
    'Winger': 'W',
    'Striker': 'ST',
    'Midfielder': 'CMF'
};

function drawReportRadar(data, templateOverride) {
    const radarCtx = document.getElementById('report-radar');
    if (!radarCtx) return;

    const posGroup = data.pos_group || 'Midfielder';
    let shortPos = templateOverride || currentRadarTemplate || RADAR_POS_MAP[posGroup] || 'CMF';
    
    // Auto-detect AMF/DMF based on actual player positions if no override is provided and it's a generic Midfielder
    if (!templateOverride && posGroup === 'Midfielder' && data.player && data.player.position) {
        if (data.player.position.includes('AMF')) {
            shortPos = 'AMF';
        } else if (data.player.position.includes('DMF')) {
            shortPos = 'DMF';
        }
    }
    
    currentRadarTemplate = shortPos;
    const metrics = RADAR_TEMPLATES[shortPos] || RADAR_TEMPLATES['CMF'];

    // Highlight the active template button
    document.querySelectorAll('#radar-templates button').forEach(b => {
        b.style.opacity = b.dataset.template === shortPos ? '1' : '0.5';
        b.style.transform = b.dataset.template === shortPos ? 'scale(1.05)' : 'scale(0.95)';
    });

    // Group metrics by category
    const grouped = {};
    metrics.forEach(m => {
        const cat = getCategory(m);
        if (!grouped[cat]) grouped[cat] = [];
        grouped[cat].push(m);
    });

    const radarLabels = [];
    const radarData = [];
    const radarRawData = [];

    Object.keys(grouped).forEach((cat, index) => {
        grouped[cat].forEach(m => {
            let shortName = m
                .replace(' per 90', '').replace('m_dribbling_index', 'Dribbling Index')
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

            let pct = 0; let raw = 0;
            if (data.all_metrics[m]) { pct = data.all_metrics[m].pct; raw = data.all_metrics[m].val; }
            radarData.push(pct); radarRawData.push(raw);
            
            let displayVal = raw;
            if (Number.isFinite(raw)) {
                displayVal = Number.isInteger(raw) ? raw : raw.toFixed(2);
            }
            let statsString = `${Math.round(pct)}% | ${displayVal}`;
            
            if (Array.isArray(labelFinal)) {
                labelFinal.push(statsString);
            } else {
                labelFinal = [labelFinal, statsString];
            }
            radarLabels.push(labelFinal);
        });
    });

    if (reportRadarInstance) reportRadarInstance.destroy();
    
    reportRadarInstance = new Chart(radarCtx.getContext('2d'), {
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
                fill: true,
                spanGaps: false
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                r: {
                    angleLines: { color: 'rgba(255, 255, 255, 0.1)' },
                    grid: { color: 'rgba(255, 255, 255, 0.1)' },
                    pointLabels: { color: 'rgba(255, 255, 255, 0.7)', font: { size: 10, family: "'Inter', sans-serif" } },
                    ticks: { display: false, min: 0, max: 100 }
                }
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: (ctx) => `Value: ${Math.round(radarRawData[ctx.dataIndex] * 100) / 100} | Percentile: ${Math.round(ctx.raw)}%`
                    }
                }
            }
        }
    });
}

const METRIC_MAPPING = {
    // 1. Finishing & Shooting
    'Goals': { cat: 'Finishing & Shooting', order: 101 },
    'Goals per 90': { cat: 'Finishing & Shooting', order: 102 },
    'Non-penalty goals': { cat: 'Finishing & Shooting', order: 103 },
    'Non-penalty goals per 90': { cat: 'Finishing & Shooting', order: 104 },
    'xG': { cat: 'Finishing & Shooting', order: 105 },
    'xG per 90': { cat: 'Finishing & Shooting', order: 106 },
    'npxG': { cat: 'Finishing & Shooting', order: 107 },
    'npxG per 90': { cat: 'Finishing & Shooting', order: 108 },
    'Shots': { cat: 'Finishing & Shooting', order: 109 },
    'Shots per 90': { cat: 'Finishing & Shooting', order: 110 },
    'Shots on target, %': { cat: 'Finishing & Shooting', order: 111 },
    'Goal conversion, %': { cat: 'Finishing & Shooting', order: 112 },
    'Head goals': { cat: 'Finishing & Shooting', order: 113 },
    'Head goals per 90': { cat: 'Finishing & Shooting', order: 114 },
    'm_goal_clinicality': { cat: 'Finishing & Shooting', order: 115 },
    
    // 2. Playmaking & Creation
    'Assists': { cat: 'Playmaking & Creation', order: 201 },
    'Assists per 90': { cat: 'Playmaking & Creation', order: 202 },
    'xA': { cat: 'Playmaking & Creation', order: 203 },
    'xA per 90': { cat: 'Playmaking & Creation', order: 204 },
    'Second assists': { cat: 'Playmaking & Creation', order: 205 },
    'Second assists per 90': { cat: 'Playmaking & Creation', order: 206 },
    'Third assists': { cat: 'Playmaking & Creation', order: 207 },
    'Third assists per 90': { cat: 'Playmaking & Creation', order: 208 },
    'Shot assists': { cat: 'Playmaking & Creation', order: 209 },
    'Shot assists per 90': { cat: 'Playmaking & Creation', order: 210 },
    'Key passes': { cat: 'Playmaking & Creation', order: 211 },
    'Key passes per 90': { cat: 'Playmaking & Creation', order: 212 },
    'Smart passes': { cat: 'Playmaking & Creation', order: 213 },
    'Smart passes per 90': { cat: 'Playmaking & Creation', order: 214 },
    'Through passes': { cat: 'Playmaking & Creation', order: 215 },
    'Through passes per 90': { cat: 'Playmaking & Creation', order: 216 },
    'Crosses': { cat: 'Playmaking & Creation', order: 217 },
    'Crosses per 90': { cat: 'Playmaking & Creation', order: 218 },
    'Accurate crosses, %': { cat: 'Playmaking & Creation', order: 219 },
    'Deep completions': { cat: 'Playmaking & Creation', order: 220 },
    'Deep completions per 90': { cat: 'Playmaking & Creation', order: 221 },
    'Estimated OBV (Total)': { cat: 'Playmaking & Creation', order: 222 },
    'Estimated OBV (Total) per 90': { cat: 'Playmaking & Creation', order: 223 },
    'm_danger_zone': { cat: 'Playmaking & Creation', order: 224 },
    'm_crossing_index': { cat: 'Playmaking & Creation', order: 225 },
    
    // 3. Progression & Possession
    'Dribbles': { cat: 'Progression & Possession', order: 301 },
    'Dribbles per 90': { cat: 'Progression & Possession', order: 302 },
    'Successful dribbles, %': { cat: 'Progression & Possession', order: 303 },
    'Progressive runs': { cat: 'Progression & Possession', order: 304 },
    'Progressive runs per 90': { cat: 'Progression & Possession', order: 305 },
    'Accelerations': { cat: 'Progression & Possession', order: 306 },
    'Accelerations per 90': { cat: 'Progression & Possession', order: 307 },
    'Touches in box': { cat: 'Progression & Possession', order: 308 },
    'Touches in box per 90': { cat: 'Progression & Possession', order: 309 },
    'Fouls suffered': { cat: 'Progression & Possession', order: 310 },
    'Fouls suffered per 90': { cat: 'Progression & Possession', order: 311 },
    'Received passes': { cat: 'Progression & Possession', order: 312 },
    'Received passes per 90': { cat: 'Progression & Possession', order: 313 },
    'm_prog_dominance': { cat: 'Progression & Possession', order: 314 },
    'm_dribbling_index': { cat: 'Progression & Possession', order: 315 },
    'm_verticality': { cat: 'Progression & Possession', order: 316 },
    'Attacking actions': { cat: 'Progression & Possession', order: 317 },
    'Attacking actions per 90': { cat: 'Progression & Possession', order: 318 },
    'm_risk_reward': { cat: 'Progression & Possession', order: 319 },
    
    // 4. Passing & Distribution
    'Passes': { cat: 'Passing & Distribution', order: 401 },
    'Passes per 90': { cat: 'Passing & Distribution', order: 402 },
    'Accurate passes, %': { cat: 'Passing & Distribution', order: 403 },
    'Forward passes': { cat: 'Passing & Distribution', order: 404 },
    'Forward passes per 90': { cat: 'Passing & Distribution', order: 405 },
    'Accurate forward passes, %': { cat: 'Passing & Distribution', order: 406 },
    'Back passes': { cat: 'Passing & Distribution', order: 407 },
    'Back passes per 90': { cat: 'Passing & Distribution', order: 408 },
    'Accurate back passes, %': { cat: 'Passing & Distribution', order: 409 },
    'Long passes': { cat: 'Passing & Distribution', order: 410 },
    'Long passes per 90': { cat: 'Passing & Distribution', order: 411 },
    'Accurate long passes, %': { cat: 'Passing & Distribution', order: 412 },
    'Short / medium passes': { cat: 'Passing & Distribution', order: 413 },
    'Short / medium passes per 90': { cat: 'Passing & Distribution', order: 414 },
    'Accurate short / medium passes, %': { cat: 'Passing & Distribution', order: 415 },
    'Progressive passes': { cat: 'Passing & Distribution', order: 416 },
    'Progressive passes per 90': { cat: 'Passing & Distribution', order: 417 },
    'Passes to final third': { cat: 'Passing & Distribution', order: 418 },
    'Passes to final third per 90': { cat: 'Passing & Distribution', order: 419 },
    'Passes to penalty area': { cat: 'Passing & Distribution', order: 420 },
    'Passes to penalty area per 90': { cat: 'Passing & Distribution', order: 421 },
    'Accurate smart passes, %': { cat: 'Passing & Distribution', order: 422 },
    
    // 5. Defending
    'Successful defensive actions': { cat: 'Defending', order: 501 },
    'Successful defensive actions per 90': { cat: 'Defending', order: 502 },
    'Interceptions': { cat: 'Defending', order: 503 },
    'Interceptions per 90': { cat: 'Defending', order: 504 },
    'PAdj Interceptions': { cat: 'Defending', order: 505 },
    'Sliding tackles': { cat: 'Defending', order: 506 },
    'Sliding tackles per 90': { cat: 'Defending', order: 507 },
    'PAdj Sliding tackles': { cat: 'Defending', order: 508 },
    'Tackles': { cat: 'Defending', order: 509 },
    'Tackles per 90': { cat: 'Defending', order: 510 },
    'PAdj Tackles & Interceptions': { cat: 'Defending', order: 511 },
    'Shots blocked': { cat: 'Defending', order: 512 },
    'Shots blocked per 90': { cat: 'Defending', order: 513 },
    'Clearances': { cat: 'Defending', order: 514 },
    'Clearances per 90': { cat: 'Defending', order: 515 },
    'Recoveries': { cat: 'Defending', order: 516 },
    'Recoveries per 90': { cat: 'Defending', order: 517 },
    'Counterpressing recoveries': { cat: 'Defending', order: 518 },
    'Counterpressing recoveries per 90': { cat: 'Defending', order: 519 },
    'm_def_read': { cat: 'Defending', order: 520 },
    
    // 6. Duels
    'Duels': { cat: 'Duels', order: 601 },
    'Duels per 90': { cat: 'Duels', order: 602 },
    'Duels won, %': { cat: 'Duels', order: 603 },
    'Defensive duels': { cat: 'Duels', order: 604 },
    'Defensive duels per 90': { cat: 'Duels', order: 605 },
    'Defensive duels won, %': { cat: 'Duels', order: 606 },
    'Offensive duels': { cat: 'Duels', order: 607 },
    'Offensive duels per 90': { cat: 'Duels', order: 608 },
    'Offensive duels won, %': { cat: 'Duels', order: 609 },
    'Aerial duels': { cat: 'Duels', order: 610 },
    'Aerial duels per 90': { cat: 'Duels', order: 611 },
    'Aerial duels won, %': { cat: 'Duels', order: 612 },
    'm_duel_efficiency': { cat: 'Duels', order: 613 },
    'm_def_duel_index': { cat: 'Duels', order: 614 },
    'm_off_duel_index': { cat: 'Duels', order: 615 },
    'm_aerial_duel_index': { cat: 'Duels', order: 616 },
    
    // 7. Goalkeeping
    'Conceded goals': { cat: 'Goalkeeping', order: 701 },
    'Conceded goals per 90': { cat: 'Goalkeeping', order: 702 },
    'xG against': { cat: 'Goalkeeping', order: 703 },
    'xG against per 90': { cat: 'Goalkeeping', order: 704 },
    'Shots against': { cat: 'Goalkeeping', order: 705 },
    'Shots against per 90': { cat: 'Goalkeeping', order: 706 },
    'Saves': { cat: 'Goalkeeping', order: 707 },
    'Saves per 90': { cat: 'Goalkeeping', order: 708 },
    'Save, %': { cat: 'Goalkeeping', order: 709 },
    'Prevented goals': { cat: 'Goalkeeping', order: 710 },
    'Prevented goals per 90': { cat: 'Goalkeeping', order: 711 },
    'Clean sheets': { cat: 'Goalkeeping', order: 712 },
    'Exits': { cat: 'Goalkeeping', order: 713 },
    'Exits per 90': { cat: 'Goalkeeping', order: 714 },
    'Aerial duels (GK)': { cat: 'Goalkeeping', order: 715 },
    'Aerial duels (GK) per 90': { cat: 'Goalkeeping', order: 716 },
    
    // 8. Set Pieces
    'Free kicks': { cat: 'Set Pieces', order: 801 },
    'Free kicks per 90': { cat: 'Set Pieces', order: 802 },
    'Corners': { cat: 'Set Pieces', order: 803 },
    'Corners per 90': { cat: 'Set Pieces', order: 804 },
    'Penalties taken': { cat: 'Set Pieces', order: 805 },
    'Penalties scored': { cat: 'Set Pieces', order: 806 },
    'Penalty conversion, %': { cat: 'Set Pieces', order: 807 },
    
    // 9. Discipline
    'Fouls': { cat: 'Discipline', order: 901 },
    'Fouls per 90': { cat: 'Discipline', order: 902 },
    'Yellow cards': { cat: 'Discipline', order: 903 },
    'Yellow cards per 90': { cat: 'Discipline', order: 904 },
    'Red cards': { cat: 'Discipline', order: 905 },
    'Red cards per 90': { cat: 'Discipline', order: 906 },
    'PAdj Fouls': { cat: 'Discipline', order: 907 },
    
    // 10. Physical & Profile
    'Age': { cat: 'Physical & Profile', order: 1001 },
    'Height': { cat: 'Physical & Profile', order: 1002 },
    'Weight': { cat: 'Physical & Profile', order: 1003 },
    'Matches played': { cat: 'Physical & Profile', order: 1004 },
    'Minutes played': { cat: 'Physical & Profile', order: 1005 },
    'Market value': { cat: 'Physical & Profile', order: 1006 }
};

function getCategory(metric) {
    if (METRIC_MAPPING[metric]) return METRIC_MAPPING[metric].cat;
    
    // Fallback heuristic for unknown metrics
    const m = metric.toLowerCase();
    
    if (m === 'age' || m === 'height' || m === 'weight' || m.includes('market value') || m.includes('matches played') || m.includes('minutes played')) return 'Physical & Profile';
    if (m.includes('corner') || m.includes('free kick') || m.includes('penalty conversion') || m.includes('penalties taken') || m.includes('penalties scored')) return 'Set Pieces';
    if (m.includes('conceded') || m.includes('prevented') || m.includes('clean sheet') || m.includes('save') || m.includes('exit') || m.includes('gk') || m.includes('against')) return 'Goalkeeping';
    if (m === 'fouls per 90' || m === 'yellow cards' || m === 'yellow cards per 90' || m === 'red cards' || m === 'red cards per 90' || m.includes('padj foul')) return 'Discipline';
    if (m.includes('dribble') || m.includes('progressive') || m.includes('accelerat') || m.includes('touch') || m.includes('received') || m.includes('fouls suffered') || m === 'm_prog_dominance' || m === 'm_dribbling_index' || m === 'm_verticality' || m.includes('attacking action') || m === 'm_risk_reward') return 'Progression & Possession';
    if (m.includes('obv') || m.includes('assist') || m.includes('xa') || m.includes('cross') || m.includes('through') || m.includes('key pass') || m.includes('smart pass') || m.includes('deep complet') || m === 'm_danger_zone' || m === 'm_crossing_index' || m.includes('final third') || m.includes('penalty area') || m === 'm_through_pass_index') return 'Playmaking & Creation';
    if (m.includes('pass')) return 'Passing & Distribution';
    if (m.includes('defensive action') || m.includes('intercept') || m.includes('tackle') || (m.includes('shot') && m.includes('block')) || m === 'm_def_read' || m.includes('clearance') || m.includes('recover')) return 'Defending';
    if (m.includes('duel') || m.includes('aerial') || m === 'm_duel_efficiency' || m === 'm_def_duel_index' || m === 'm_off_duel_index' || m === 'm_aerial_duel_index') return 'Duels';
    if (m.includes('goal') || m.includes('xg') || m.includes('shot') || m.includes('head') || m === 'm_goal_clinicality') return 'Finishing & Shooting';
    
    return 'Other';
}

function renderFullStats(data) {
    const container = document.getElementById('full-stats-container');
    container.innerHTML = '<h2 style="margin: 0; color: var(--text-primary); font-size: 1.5rem; display: flex; align-items: center; justify-content: space-between;">Detailed Player Card <span style="font-size: 0.8rem; background: rgba(255,255,255,0.1); padding: 4px 8px; border-radius: 4px; font-weight: normal;">Percentiles vs ' + data.pos_group + ' Pool</span></h2>';
    
    const categorized = { 
        'Finishing & Shooting': [], 
        'Playmaking & Creation': [], 
        'Passing & Distribution': [], 
        'Progression & Possession': [], 
        'Duels': [], 
        'Defending': [], 
        'Set Pieces': [],
        'Discipline': [], 
        'Goalkeeping': [], 
        'Physical & Profile': [],
        'Other': [] 
    };
    
    Object.keys(data.all_metrics).forEach(m => {
        const cat = getCategory(m);
        if (!categorized[cat]) categorized[cat] = [];
        categorized[cat].push(m);
    });

    Object.keys(categorized).forEach(cat => {
        if (cat === 'Goalkeeping' && data.pos_group !== 'GK') return;
        const metrics = categorized[cat];
        if (metrics.length === 0) return;
        
        let html = `
        <div class="card glass-panel" style="padding: 15px;">
            <h3 style="margin: 0 0 15px 0; font-size: 1.1rem; color: var(--accent-secondary); border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 5px;">${cat}</h3>
            <div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 15px;">
        `;
        
        metrics.sort((a, b) => {
            const orderA = METRIC_MAPPING[a] ? METRIC_MAPPING[a].order : 9999;
            const orderB = METRIC_MAPPING[b] ? METRIC_MAPPING[b].order : 9999;
            if (orderA === 9999 && orderB === 9999) return a.localeCompare(b);
            return orderA - orderB;
        }).forEach(m => {
            const stat = data.all_metrics[m];
            const pct = Math.round(stat.pct);
            let color = '#fb7185'; // Low (Muted Rose/Red)
            if (pct >= 90) color = '#22d3ee'; // Elite (Cyan - sleek & readable on dark blue)
            else if (pct >= 75) color = '#4ade80'; // High (Soft Pastel Green)
            else if (pct >= 25) color = '#94a3b8'; // Medium (Slate Gray - sober)
            
            html += `
            <div style="background: rgba(0,0,0,0.2); padding: 10px; border-radius: 6px; border: 1px solid rgba(255,255,255,0.05);">
                <div style="display: flex; justify-content: space-between; margin-bottom: 5px; font-size: 0.85rem;">
                    <span style="font-weight: 500;">${m}</span>
                    <span style="font-weight: bold; color: ${color};">${stat.val.toFixed(2)} <span style="font-size: 0.75rem; opacity: 0.7;">(${pct}%)</span></span>
                </div>
                <div style="width: 100%; height: 6px; background: rgba(0,0,0,0.3); border-radius: 3px; overflow: hidden;">
                    <div style="height: 100%; width: ${pct}%; background: ${color}; border-radius: 3px;"></div>
                </div>
            </div>
            `;
        });
        
        html += `</div></div>`;
        container.innerHTML += html;
    });
}

// ---- Radar Template Buttons ----
document.querySelectorAll('#radar-templates button').forEach(btn => {
    btn.style.transition = 'all 0.2s';
    btn.addEventListener('click', (e) => {
        if (!currentReportData) return;
        const tpl = e.target.dataset.template;
        drawReportRadar(currentReportData, tpl);
    });
});

// ---- Radar Modal (Click to Enlarge) ----
const radarModal = document.getElementById('radar-modal');
const radarClickTarget = document.getElementById('radar-container-click');

if (radarClickTarget && radarModal) {
    radarClickTarget.addEventListener('click', () => {
        if (!currentReportData) return;
        const p = currentReportData.player;

        document.getElementById('modal-radar-title').textContent = p.name || 'Player';
        
        let modalWarningHtml = '';
        if (p.minutes_played && currentReportData.min_minutes && p.minutes_played < currentReportData.min_minutes) {
            modalWarningHtml += ` <span style="color: var(--warning); font-size: 0.9em; margin-left: 5px; background: rgba(255, 165, 0, 0.1); padding: 2px 6px; border-radius: 4px;">⚠️ Insufficient Mins</span>`;
        }
        
        let modalPoolHtml = `${currentReportData.pool_size || 0} players`;
        if (currentReportData.pool_type === "Global") {
            modalPoolHtml += ` <span style="color: var(--danger); font-size: 0.9em; margin-left: 5px; background: rgba(255, 0, 0, 0.1); padding: 2px 6px; border-radius: 4px;">⚠️ Global Pool Fallback</span>`;
        } else if (currentReportData.pool_type === "League") {
            modalPoolHtml += ` <span style="color: var(--success); font-size: 0.9em; margin-left: 5px; background: rgba(0, 255, 0, 0.1); padding: 2px 6px; border-radius: 4px;">🎯 League Pool</span>`;
        }

        document.getElementById('modal-radar-subtitle').innerHTML = `ID: ${currentWyscoutId || '-'} | ${p.age || '-'} y/o | ${p.minutes_played || '-'} mins${modalWarningHtml} | ${p.team || ''} | ${p.position || ''} &bull; Evaluated as ${currentReportData.pos_group || ''} | ${modalPoolHtml} | Min. ${currentReportData.min_minutes || 0} mins`;
        document.getElementById('modal-radar-value').textContent = '';

        // Center Logo (Elemento Logo instead of team logo)
        const centerLogo = document.getElementById('radar-center-logo');
        centerLogo.src = 'company_logo.png';
        centerLogo.style.display = 'block';

        // Draw modal radar with same template
        drawModalRadar(currentReportData, currentRadarTemplate);

        radarModal.style.display = 'flex';
    });

    document.getElementById('close-modal').addEventListener('click', () => {
        radarModal.style.display = 'none';
    });

    radarModal.addEventListener('click', (e) => {
        if (e.target === radarModal) radarModal.style.display = 'none';
    });
}

function drawModalRadar(data, templateKey) {
    const modalCtx = document.getElementById('radar-chart-modal');
    if (!modalCtx) return;

    const shortPos = templateKey || currentRadarTemplate || 'CMF';
    const metrics = RADAR_TEMPLATES[shortPos] || RADAR_TEMPLATES['CMF'];

    const grouped = {};
    metrics.forEach(m => {
        const cat = getCategory(m);
        if (!grouped[cat]) grouped[cat] = [];
        grouped[cat].push(m);
    });

    const radarLabels = [];
    const radarData = [];
    const radarRawData = [];

    Object.keys(grouped).forEach((cat, index) => {
        grouped[cat].forEach(m => {
            let shortName = m
                .replace(' per 90', '').replace('m_dribbling_index', 'Dribbling Index')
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

            let pct = 0; let raw = 0;
            if (data.all_metrics[m]) { pct = data.all_metrics[m].pct; raw = data.all_metrics[m].val; }
            radarData.push(pct); radarRawData.push(raw);
            
            let displayVal = raw;
            if (Number.isFinite(raw)) {
                displayVal = Number.isInteger(raw) ? raw : raw.toFixed(2);
            }
            let statsString = `${Math.round(pct)}% | ${displayVal}`;
            
            if (Array.isArray(labelFinal)) {
                labelFinal.push(statsString);
            } else {
                labelFinal = [labelFinal, statsString];
            }
            radarLabels.push(labelFinal);
        });
    });

    if (modalRadarInstance) modalRadarInstance.destroy();

    const segmentColors = radarData.map(v => {
        if (v === null) return 'transparent';
        if (v >= 90) return 'rgba(30, 58, 138, 0.6)';
        if (v >= 65) return 'rgba(16, 185, 129, 0.5)';
        if (v >= 35) return 'rgba(245, 158, 11, 0.4)';
        return 'rgba(239, 68, 68, 0.35)';
    });
    const segmentBorders = radarData.map(v => {
        if (v === null) return 'transparent';
        if (v >= 90) return 'rgba(96, 165, 250, 1)'; // Lighter blue
        if (v >= 65) return 'rgba(52, 211, 153, 1)'; // Lighter emerald
        if (v >= 35) return 'rgba(251, 191, 36, 1)'; // Lighter amber
        return 'rgba(248, 113, 113, 1)'; // Lighter red
    });

    const showTop5 = document.getElementById('toggle-top5') ? document.getElementById('toggle-top5').checked : false;
    const showAvg = document.getElementById('toggle-avg') ? document.getElementById('toggle-avg').checked : false;

    const datasetsModal = [];
    if (showTop5) {
        datasetsModal.push({
            label: 'Top 5%',
            data: radarData.map(() => 95),
            backgroundColor: 'rgba(255, 215, 0, 0.05)',
            borderColor: 'rgba(255, 215, 0, 0.3)',
            borderDash: [5, 5],
            borderWidth: 1,
            pointRadius: 0,
            fill: true
        });
    }
    if (showAvg) {
        datasetsModal.push({
            label: 'League Average',
            data: radarData.map(() => 50),
            backgroundColor: 'rgba(255, 255, 255, 0.05)',
            borderColor: 'rgba(255, 255, 255, 0.2)',
            borderDash: [5, 5],
            borderWidth: 1,
            pointRadius: 0,
            fill: true
        });
    }
    datasetsModal.push(
        {
            label: 'Percentile',
            data: radarData,
            backgroundColor: segmentColors,
            borderColor: segmentBorders,
            borderWidth: 2
        }
    );

    if (modalRadarInstance) modalRadarInstance.destroy();

    modalRadarInstance = new Chart(modalCtx.getContext('2d'), {
        type: 'polarArea',
        data: {
            labels: radarLabels,
            datasets: datasetsModal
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
                        label: (ctx) => `Value: ${Math.round(radarRawData[ctx.dataIndex] * 100) / 100} | Percentile: ${Math.round(ctx.raw)}%`
                    }
                }
            }
        }
    });
}

// --- SHORTLIST LOGIC ---
let userShortlists = {}; // { "Estonia": [...], "Main Shortlist": [...] }

async function checkShortlistStatus() {
    try {
        const resMe = await fetch('/api/auth/me');
        if (!resMe.ok) return;
        const me = await resMe.json();
        
        if (!me.username || me.username === 'Guest' || me.username === 'ElementoGuest') {
            document.getElementById('btn-shortlist').style.display = 'none';
            return;
        }

        document.getElementById('btn-shortlist').style.display = 'inline-block';
        await fetchShortlists();
    } catch (e) {
        console.error('Error checking shortlist', e);
    }
}

async function fetchShortlists() {
    try {
        const res = await fetch('/api/shortlist/my');
        if (res.ok) {
            const data = await res.json();
            userShortlists = data.shortlists || {};
        }
    } catch (e) {
        console.error(e);
    }
}

function getListsContainingPlayer() {
    const lists = [];
    for (const [listName, players] of Object.entries(userShortlists)) {
        const hasPlayer = players.some(p => 
            String(p.wyscout_id) === String(currentWyscoutId) && 
            p.team === currentTeam && 
            p.season === currentSeason
        );
        if (hasPlayer) lists.push(listName);
    }
    return lists;
}

window.showShortlistModal = function() {
    if (!currentWyscoutId || !currentTeam || !currentSeason) return;
    
    // Open modal and populate list
    const modalList = document.getElementById('shortlist-modal-list');
    modalList.innerHTML = '';
    
    const listsContaining = getListsContainingPlayer();
    
    for (const listName of Object.keys(userShortlists)) {
        const isSaved = listsContaining.includes(listName);
        
        const div = document.createElement('div');
        div.style.display = 'flex';
        div.style.justifyContent = 'space-between';
        div.style.alignItems = 'center';
        div.style.background = 'rgba(255,255,255,0.05)';
        div.style.padding = '10px 15px';
        div.style.borderRadius = '8px';
        
        const nameSpan = document.createElement('span');
        nameSpan.textContent = listName;
        nameSpan.style.color = 'white';
        
        const btn = document.createElement('button');
        btn.style.padding = '5px 10px';
        btn.style.borderRadius = '6px';
        btn.style.border = 'none';
        btn.style.cursor = 'pointer';
        btn.style.fontWeight = 'bold';
        
        if (isSaved) {
            btn.textContent = 'Remove';
            btn.style.background = 'rgba(239, 68, 68, 0.2)';
            btn.style.color = '#ef4444';
            btn.onclick = () => updateShortlist(listName, 'remove');
        } else {
            btn.textContent = 'Add to Shortlist';
            btn.style.background = 'rgba(16, 185, 129, 0.2)';
            btn.style.color = '#10b981';
            btn.onclick = () => updateShortlist(listName, 'add');
        }
        
        div.appendChild(nameSpan);
        div.appendChild(btn);
        modalList.appendChild(div);
    }
    
    document.getElementById('shortlist-modal').style.display = 'flex';
};

window.createNewShortlistAndSave = async function() {
    const input = document.getElementById('new-shortlist-name');
    const listName = input.value.trim();
    if (!listName) return alert('Please enter a name');
    
    try {
        const res = await fetch('/api/shortlist/create', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({list_name: listName})
        });
        
        if (res.ok) {
            input.value = '';
            // Now save to it
            await updateShortlist(listName, 'add');
        } else {
            const data = await res.json();
            alert(data.message || 'Failed to create shortlist');
        }
    } catch (e) {
        console.error(e);
        alert('Error creating shortlist');
    }
};

async function updateShortlist(listName, action) {
    const endpoint = action === 'add' ? '/api/shortlist/add' : '/api/shortlist/remove';
    const payload = {
        wyscout_id: String(currentWyscoutId),
        team: currentTeam,
        season: currentSeason,
        list_name: listName,
        name: document.getElementById('r-name').textContent,
        position: document.getElementById('r-details').textContent.split('|')[1]?.trim() || '-',
        age: parseInt(document.getElementById('r-tm-info').textContent.match(/\d+/) ? document.getElementById('r-tm-info').textContent.match(/\d+/)[0] : 0)
    };
    
    try {
        const res = await fetch(endpoint, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        
        if (res.ok) {
            await fetchShortlists();
            toggleShortlist(); // refresh modal
        } else {
            alert('Failed to update shortlist.');
        }
    } catch (e) {
        console.error(e);
        alert('Error updating shortlist.');
    }
}

// Hook into initial load to check status
document.addEventListener('DOMContentLoaded', () => {
    setTimeout(checkShortlistStatus, 1500); // Check shortly after load
});
