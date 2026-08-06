const RADAR_TEMPLATES = {
    'GK': ['Conceded goals per 90', 'Shots against per 90', 'Save, %', 'Prevented goals per 90', 'Exits per 90', 'Passes per 90', 'Long passes per 90', 'Forward passes per 90'],
    'CB': ['Successful defensive actions per 90', 'Aerial duels won per 90', 'Aerial duels won, %', 'Defensive duels won, %', 'PAdj Interceptions', 'PAdj Sliding tackles', 'Shots blocked per 90', 'Fouls per 90', 'Accurate passes, %', 'Progressive passes per 90', 'Passes to final third per 90', 'Forward passes per 90', 'Accurate long passes, %', 'Progressive runs per 90'],
    'FB': ['Successful defensive actions per 90', 'PAdj Sliding tackles', 'Defensive duels won, %', 'Shots blocked per 90', 'PAdj Interceptions', 'Aerial duels won per 90', 'Aerial duels won, %', 'Long passes per 90', 'Crosses per 90', 'Crosses to goalie box per 90', 'Assists per 90', 'Progressive passes per 90', 'Progressive runs per 90', 'Dribbles per 90', 'Fouls per 90'],
    'DMF': ['Successful defensive actions per 90', 'Defensive duels won, %', 'PAdj Interceptions', 'PAdj Sliding tackles', 'Aerial duels won per 90', 'Aerial duels won, %', 'Shots blocked per 90', 'Fouls suffered per 90', 'Fouls per 90', 'Yellow cards per 90', 'Passes per 90', 'Accurate passes, %', 'Forward passes per 90', 'Progressive passes per 90', 'Accurate long passes, %', 'Accurate short / medium passes, %', 'Progressive runs per 90', 'm_dribbling_index'],
    'CMF': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Accurate passes, %', 'Accurate long passes, %', 'Accurate crosses, %', 'Accurate smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90'],
    'AMF': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Accurate passes, %', 'Accurate long passes, %', 'Accurate crosses, %', 'Accurate smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90'],
    'W': ['Successful defensive actions per 90', 'Defensive duels won, %', 'PAdj Interceptions', 'Progressive passes per 90', 'Passes to penalty area per 90', 'Accurate crosses, %', 'Touches in box per 90', 'Goal conversion, %', 'Non-penalty goals per 90', 'Defensive duels won, %', 'Defensive duels per 90', 'Aerial duels won, %', 'Successful dribbles per 90', 'Successful dribbles, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Key passes per 90'],
    'ST': ['Successful defensive actions per 90', 'PAdj Tackles & Interceptions', 'Aerial duels won, %', 'Accurate passes, %', 'Accurate long passes, %', 'Accurate crosses, %', 'Accurate smart passes, %', 'Shot assists per 90', 'xA per 90', 'Assists per 90', 'Second assists per 90', 'Smart passes per 90', 'npxG per 90', 'Non-penalty goals per 90', 'Goal conversion, %', 'Shots per 90', 'Touches in box per 90', 'Successful dribbles, %', 'Progressive runs per 90', 'Progressive passes per 90']
};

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
    if (m.includes('assist') || m.includes('xa') || m.includes('cross') || m.includes('through') || m.includes('key pass') || m.includes('smart pass') || m.includes('deep complet') || m === 'm_danger_zone' || m === 'm_crossing_index' || m.includes('final third') || m.includes('penalty area') || m === 'm_through_pass_index') return 'Playmaking & Creation';
    if (m.includes('pass')) return 'Passing & Distribution';
    if (m.includes('defensive action') || m.includes('intercept') || m.includes('tackle') || (m.includes('shot') && m.includes('block')) || m === 'm_def_read' || m.includes('clearance') || m.includes('recover')) return 'Defending';
    if (m.includes('duel') || m.includes('aerial') || m === 'm_duel_efficiency' || m === 'm_def_duel_index' || m === 'm_off_duel_index' || m === 'm_aerial_duel_index') return 'Duels';
    if (m.includes('goal') || m.includes('xg') || m.includes('shot') || m.includes('head') || m === 'm_goal_clinicality') return 'Finishing & Shooting';
    
    return 'Other';
}

let playerA = null;
let playerB = null;
let dualRadarInstance = null;
let currentRadarTemplate = 'CMF';

// Helper for safe images
function setSafeImage(imgElement, url) {
    if (!imgElement) return;
    if (!url) { imgElement.src = ''; return; }
    if (url.includes('transfermarkt')) imgElement.referrerPolicy = 'no-referrer';
    else imgElement.referrerPolicy = 'no-referrer-when-downgrade';
    imgElement.src = url;
}

// Setup search logic for a given side
function setupSearch(side) {
    const input = document.getElementById(`search-${side}`);
    const dropdown = document.getElementById(`dropdown-${side}`);
    let timeout = null;

    input.addEventListener('input', (e) => {
        const q = e.target.value.trim();
        if (q.length < 2) {
            dropdown.innerHTML = '';
            dropdown.classList.add('hidden');
            return;
        }

        if (timeout) clearTimeout(timeout);
        timeout = setTimeout(async () => {
            try {
                const res = await fetch(`/api/report/search?q=${encodeURIComponent(q)}`);
                if (res.ok) {
                    const data = await res.json();
                    renderDropdown(side, data.results, dropdown, input);
                }
            } catch (err) {
                console.error(err);
            }
        }, 300);
    });
    
    document.addEventListener('click', (e) => {
        if (!input.contains(e.target) && !dropdown.contains(e.target)) {
            dropdown.classList.add('hidden');
        }
    });
}

function renderDropdown(side, results, dropdown, input) {
    dropdown.innerHTML = '';
    if (results.length === 0) {
        dropdown.innerHTML = '<div style="padding: 15px; color: var(--text-muted)">No players found.</div>';
        dropdown.classList.remove('hidden');
        return;
    }

    results.forEach(p => {
        const item = document.createElement('div');
        item.className = 'search-item';
        item.innerHTML = `
            <img src="${p.image || ''}" ${p.image && p.image.includes('transfermarkt') ? 'referrerpolicy="no-referrer"' : ''} onerror="this.src='data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI1MCIgaGVpZ2h0PSI1MCI+PHJlY3Qgd2lkdGg9IjUwIiBoZWlnaHQ9IjUwIiBmaWxsPSIjMzMzIi8+PC9zdmc+'" alt="" style="width: 40px; height: 40px; border-radius: 50%; object-fit: cover;">
            <div class="search-item-info">
                <span style="font-weight: 600; color: white;">${p.name}</span>
                <span class="search-item-team">${p.team || 'Unknown'} (${p.season || '-'}) | Age: ${p.age}</span>
            </div>
        `;
        item.addEventListener('click', () => {
            input.value = p.name;
            dropdown.classList.add('hidden');
            loadPlayer(side, p.id, p.team, p.season);
        });
        dropdown.appendChild(item);
    });
    dropdown.classList.remove('hidden');
}

function getTemplateForPosGroup(posGroup) {
    if (!posGroup) return 'CMF';
    const p = posGroup.toLowerCase();
    if (p.includes('goalkeeper')) return 'GK';
    if (p.includes('center back')) return 'CB';
    if (p.includes('full back') || p.includes('wing back')) return 'FB';
    if (p.includes('defensive midfielder')) return 'DMF';
    if (p.includes('attacking midfielder')) return 'AMF';
    if (p.includes('central midfielder') || p.includes('midfielder')) return 'CMF';
    if (p.includes('winger')) return 'W';
    if (p.includes('forward') || p.includes('striker')) return 'CF';
    return 'CMF';
}

async function loadPlayer(side, wyscout_id, teamName, season = null) {
    try {
        const minMins = parseInt(document.getElementById('min-minutes').value) || 500;
        const res = await fetch('/api/report/generate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ wyscout_id: wyscout_id, team: teamName, season: season, skip_scraping: true, min_minutes: minMins })
        });

        if (res.ok) {
            const data = await res.json();
            data.wyscout_id = wyscout_id;
            
            if (side === 'a') {
                playerA = data;
                currentRadarTemplate = getTemplateForPosGroup(data.pos_group);
            }
            else {
                playerB = data;
            }
            
            updatePlayerCard(side, data);
            
            if (playerA && playerB) {
                document.getElementById('arena-controls').style.display = 'flex';
                document.getElementById('radar-templates-container').style.display = 'flex';
                document.getElementById('view-radar').style.display = 'flex';
                document.getElementById('view-tow').style.display = 'none';
                
                buildTemplateButtons();
                evaluateArena();
            }
        }
    } catch (err) {
        console.error(err);
    }
}

function updatePlayerCard(side, data) {
    const p = data.player;
    document.getElementById(`name-${side}`).textContent = p.name;
    
    const subtitle = `${p.age || '-'} y/o | ${p.minutes_played || '-'} mins | ${p.team || ''} | ${p.position || ''} - Evaluated as ${data.pos_group || ''} | ${data.pool_size || 0} players | Min. ${data.min_minutes || 0} mins`;
    document.getElementById(`info-${side}`).textContent = subtitle;
    
    const imgElement = document.getElementById(`img-${side}`);
    if (p.team_logo) {
        setSafeImage(imgElement, p.team_logo);
    } else {
        imgElement.src = "data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSI1MCIgaGVpZ2h0PSI1MCI+PHJlY3Qgd2lkdGg9IjUwIiBoZWlnaHQ9IjUwIiBmaWxsPSIjMzMzIi8+PC9zdmc+";
    }

    document.getElementById(`card-${side}`).className = `player-card active${side === 'b' ? '-b' : ''}`;

    // Populate Evaluate As dropdown
    const evalContainer = document.getElementById(`eval-container-${side}`);
    const evalSelect = document.getElementById(`eval-select-${side}`);
    if (data.available_pos_groups && data.available_pos_groups.length > 0) {
        evalSelect.innerHTML = '';
        data.available_pos_groups.forEach(pos => {
            const opt = document.createElement('option');
            opt.value = pos;
            opt.textContent = pos;
            if (pos === data.pos_group) opt.setAttribute('selected', 'selected');
            evalSelect.appendChild(opt);
        });
        
        // Remove old event listener if exists to prevent duplicates
        const newSelect = evalSelect.cloneNode(true);
        evalSelect.parentNode.replaceChild(newSelect, evalSelect);
        newSelect.value = data.pos_group;
        
        newSelect.addEventListener('change', async (e) => {
            const newPos = e.target.value;
            try {
                const minMins = parseInt(document.getElementById('min-minutes').value) || 500;
                const res = await fetch('/api/report/generate', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({ wyscout_id: data.wyscout_id, team: data.player.team, pos_group: newPos, skip_scraping: true, min_minutes: minMins })
                });
                if (res.ok) {
                    const newData = await res.json();
                    newData.wyscout_id = data.wyscout_id;
                    if (side === 'a') {
                        playerA = newData;
                        currentRadarTemplate = getTemplateForPosGroup(newData.pos_group);
                        buildTemplateButtons();
                    } else {
                        playerB = newData;
                    }
                    updatePlayerCard(side, newData);
                    evaluateArena();
                }
            } catch (err) {
                console.error(err);
            }
        });
        evalContainer.style.display = 'block';
    } else {
        evalContainer.style.display = 'none';
    }
}

function buildTemplateButtons() {
    const container = document.getElementById('radar-templates');
    container.innerHTML = '';
    
    Object.keys(RADAR_TEMPLATES).forEach(tpl => {
        const btn = document.createElement('button');
        btn.className = `template-btn ${tpl === currentRadarTemplate ? 'active' : ''}`;
        btn.textContent = tpl;
        btn.dataset.template = tpl;
        btn.addEventListener('click', (e) => {
            currentRadarTemplate = e.target.dataset.template;
            
            document.querySelectorAll('.template-btn').forEach(b => {
                b.classList.remove('active');
            });
            e.target.classList.add('active');
            
            evaluateArena();
        });
        container.appendChild(btn);
    });
}

document.getElementById('smart-adjust').addEventListener('change', evaluateArena);

document.getElementById('min-minutes').addEventListener('change', () => {
    if (playerA) loadPlayer('a', playerA.wyscout_id, playerA.player.team, playerA.player.season);
    if (playerB) loadPlayer('b', playerB.wyscout_id, playerB.player.team, playerB.player.season);
});

// View Toggles
document.getElementById('btn-view-radar').addEventListener('click', () => {
    document.getElementById('btn-view-radar').classList.add('active');
    document.getElementById('btn-view-tow').classList.remove('active');
    document.getElementById('view-radar').style.display = 'flex';
    document.getElementById('view-tow').style.display = 'none';
    document.getElementById('radar-templates-container').style.display = 'flex';
});

document.getElementById('btn-view-tow').addEventListener('click', () => {
    document.getElementById('btn-view-tow').classList.add('active');
    document.getElementById('btn-view-radar').classList.remove('active');
    document.getElementById('view-tow').style.display = 'flex';
    document.getElementById('view-radar').style.display = 'none';
    document.getElementById('radar-templates-container').style.display = 'none';
});

function evaluateArena() {
    if (!playerA || !playerB) return;
    
    const useSmartAdjust = document.getElementById('smart-adjust').checked;
    const coefA = playerA.player.league_coefficient || 0.6;
    const coefB = playerB.player.league_coefficient || 0.6;
    
    const warning = document.getElementById('discrepancy-warning');
    if (Math.abs(coefA - coefB) > 0.15 && useSmartAdjust) {
        warning.style.display = 'flex';
        warning.innerHTML = `<span>&#9888;</span><span>Warning: Massive competitiveness discrepancy (${playerA.player.competition || 'A'} [${coefA.toFixed(2)}] vs ${playerB.player.competition || 'B'} [${coefB.toFixed(2)}]). Smart Adjust enabled.</span>`;
    } else {
        warning.style.display = 'none';
    }

    const metricsA = {};
    const metricsB = {};
    
    if (playerA.all_metrics) {
        Object.keys(playerA.all_metrics).forEach(m => { metricsA[m] = playerA.all_metrics[m].pct; });
    }
    if (playerB.all_metrics) {
        Object.keys(playerB.all_metrics).forEach(m => { metricsB[m] = playerB.all_metrics[m].pct; });
    }

    const sharedKeys = Object.keys(metricsA).filter(k => Object.keys(metricsB).includes(k));
    
    if (sharedKeys.length === 0) {
        document.getElementById('tow-content').innerHTML = '<div style="color:var(--text-muted); text-align:center;">No shared metrics found to compare.</div>';
        return;
    }

    const adjustedA = {};
    const adjustedB = {};
    sharedKeys.forEach(k => {
        adjustedA[k] = useSmartAdjust ? metricsA[k] * coefA : metricsA[k];
        adjustedB[k] = useSmartAdjust ? metricsB[k] * coefB : metricsB[k];
    });

    renderDualRadar(adjustedA, adjustedB, playerA, playerB);
    
    const towKeys = [...sharedKeys].sort((a, b) => Math.abs(adjustedB[b] - adjustedA[b]) - Math.abs(adjustedB[a] - adjustedA[a]));
    renderTugOfWar(towKeys, adjustedA, adjustedB, playerA, playerB);
    calculateSimilarity(sharedKeys, adjustedA, adjustedB);
}

function renderTugOfWar(keys, dataA, dataB, pAData, pBData) {
    const container = document.getElementById('tow-content');
    container.innerHTML = '';
    document.getElementById('tow-placeholder').style.display = 'none';
    
    const uniqueCategories = [...new Set(keys.map(k => getCategory(k)))];
    const order = ['Finishing & Shooting', 'Playmaking & Creation', 'Progression & Possession', 'Passing & Distribution', 'Defending', 'Duels', 'Physical & Profile', 'Set Pieces', 'Goalkeeping', 'Discipline', 'Other'];
    uniqueCategories.sort((a, b) => {
        let ia = order.indexOf(a); if(ia === -1) ia = 99;
        let ib = order.indexOf(b); if(ib === -1) ib = 99;
        return ia - ib;
    });
    
    uniqueCategories.forEach(cat => {
        if (cat === 'Goalkeeping' && playerA.pos_group !== 'GK' && playerB.pos_group !== 'GK') return;
        
        const catKeys = keys.filter(k => getCategory(k) === cat);
        if (catKeys.length === 0) return;
        
        const catContainer = document.createElement('div');
        catContainer.className = 'tow-category';
        
        const catHeader = document.createElement('div');
        catHeader.innerHTML = `<h3 style="color: var(--accent-secondary); margin: 0 0 15px 0; border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 5px; text-align: center;">${cat}</h3>`;
        catContainer.appendChild(catHeader);
        
        const scrollContainer = document.createElement('div');
        scrollContainer.style.maxHeight = '275px';
        scrollContainer.style.overflowY = 'auto';
        scrollContainer.style.paddingRight = '10px';
        
        catKeys.sort((a, b) => {
            const orderA = METRIC_MAPPING[a] ? METRIC_MAPPING[a].order : 9999;
            const orderB = METRIC_MAPPING[b] ? METRIC_MAPPING[b].order : 9999;
            
            if (orderA === 9999 && orderB === 9999) return a.localeCompare(b);
            return orderA - orderB;
        });
        
        catKeys.forEach(k => {
            const valA = dataA[k] || 0;
            const valB = dataB[k] || 0;
            
            const rawA = pAData.all_metrics[k]?.val || 0;
            const rawB = pBData.all_metrics[k]?.val || 0;
            
            const displayRawA = Number.isInteger(rawA) ? rawA : rawA.toFixed(2);
            const displayRawB = Number.isInteger(rawB) ? rawB : rawB.toFixed(2);
            
            const maxVal = Math.max(100, valA, valB);
            const widthA = (valA / maxVal) * 100;
            const widthB = (valB / maxVal) * 100;

            const row = document.createElement('div');
            row.className = 'tow-row';
            
            row.innerHTML = `
                <div class="tow-label">${k}</div>
                <div style="display: flex; align-items: center; width: 100%; justify-content: space-between;">
                    <div class="tow-value left-val ${valA >= valB ? 'winner-val' : ''}" style="width: 70px; text-align: right;">
                        ${displayRawA} <span style="font-size:0.7rem; color:var(--text-muted);">(${Math.round(valA)}%)</span>
                    </div>
                    
                    <div class="tow-bar-container" style="flex: 1; margin: 0 8px; min-width: 60px;">
                        <div class="tow-half left">
                            <div class="tow-bar left" style="width: 0%;"></div>
                        </div>
                        <div class="tow-center-line"></div>
                        <div class="tow-half right">
                            <div class="tow-bar right" style="width: 0%;"></div>
                        </div>
                    </div>
                    
                    <div class="tow-value right-val ${valB > valA ? 'winner-val' : ''}" style="width: 70px; text-align: left;">
                        ${displayRawB} <span style="font-size:0.7rem; color:var(--text-muted);">(${Math.round(valB)}%)</span>
                    </div>
                </div>
            `;
            
            scrollContainer.appendChild(row);

            setTimeout(() => {
                row.querySelector('.tow-bar.left').style.width = `${widthA}%`;
                row.querySelector('.tow-bar.right').style.width = `${widthB}%`;
            }, 50);
        });
        
        catContainer.appendChild(scrollContainer);
        container.appendChild(catContainer);
    });
}

function renderDualRadar(dataA, dataB, pAData, pBData) {
    const metrics = RADAR_TEMPLATES[currentRadarTemplate] || RADAR_TEMPLATES['CMF'];
    
    const grouped = {};
    metrics.forEach(m => {
        const cat = getCategory(m);
        if (!grouped[cat]) grouped[cat] = [];
        grouped[cat].push(m);
    });

    const radarLabels = [];
    const radarDataA = [];
    const radarDataB = [];
    const rawDataA = [];
    const rawDataB = [];

    Object.keys(grouped).forEach((cat) => {
        grouped[cat].forEach(m => {
            let shortName = m.replace(' per 90', '').replace('m_dribbling_index', 'Dribbling Index');
            let words = shortName.split(' ');
            let labelFinal = shortName;
            if (words.length > 2) {
                let mid = Math.ceil(words.length / 2);
                labelFinal = [words.slice(0, mid).join(' '), words.slice(mid).join(' ')];
            }

            radarDataA.push(dataA[m] || 0);
            radarDataB.push(dataB[m] || 0);
            rawDataA.push(pAData.all_metrics[m]?.val || 0);
            rawDataB.push(pBData.all_metrics[m]?.val || 0);
            radarLabels.push(labelFinal);
        });
    });

    const ctx = document.getElementById('dualRadar').getContext('2d');
    const customLegend = document.getElementById('radar-legend');
    if(customLegend) {
        customLegend.style.display = 'flex';
        document.getElementById('legend-player-a').innerText = pAData.player.name;
        document.getElementById('legend-player-b').innerText = pBData.player.name;
    }
    if (dualRadarInstance) dualRadarInstance.destroy();
    
    dualRadarInstance = new Chart(ctx, {
        type: 'radar',
        data: {
            labels: radarLabels,
            datasets: [
                {
                    label: pAData.player.name,
                    data: radarDataA,
                    backgroundColor: 'rgba(56, 189, 248, 0.4)',
                    borderColor: '#38bdf8',
                    pointBackgroundColor: '#38bdf8',
                    borderWidth: 2,
                    fill: true
                },
                {
                    label: pBData.player.name,
                    data: radarDataB,
                    backgroundColor: 'rgba(245, 158, 11, 0.4)',
                    borderColor: '#f59e0b',
                    pointBackgroundColor: '#f59e0b',
                    borderWidth: 2,
                    fill: true
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                r: {
                    angleLines: { color: 'rgba(255, 255, 255, 0.1)' },
                    grid: { color: 'rgba(255, 255, 255, 0.1)' },
                    pointLabels: { color: '#94a3b8', font: { size: 11, family: 'Inter' } },
                    ticks: { display: false, max: 100, min: 0 }
                }
            },
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            const dsIndex = context.datasetIndex;
                            const idx = context.dataIndex;
                            const rawVal = dsIndex === 0 ? rawDataA[idx] : rawDataB[idx];
                            const displayRaw = Number.isInteger(rawVal) ? rawVal : rawVal.toFixed(2);
                            return `${context.dataset.label}: ${displayRaw} (${Math.round(context.raw)}%)`;
                        }
                    }
                }
            }
        }
    });
}

function calculateSimilarity(keys, dataA, dataB) {
    let sumSq = 0;
    keys.forEach(k => {
        sumSq += Math.pow((dataA[k] || 0) - (dataB[k] || 0), 2);
    });
    const maxDist = Math.sqrt(10000 * keys.length);
    const actualDist = Math.sqrt(sumSq);
    
    let sim = 100 * (1 - (actualDist / maxDist));
    if (sim < 0) sim = 0;
    
    const simEl = document.getElementById('similarity-val');
    if (simEl) simEl.textContent = `${sim.toFixed(1)}%`;
}

const urlParams = new URLSearchParams(window.location.search);
const pA = urlParams.get('playerA');
const tA = urlParams.get('teamA');
const sA = urlParams.get('seasonA');
if (pA) {
    loadPlayer('a', parseInt(pA), tA, sA);
}

setupSearch('a');
setupSearch('b');
