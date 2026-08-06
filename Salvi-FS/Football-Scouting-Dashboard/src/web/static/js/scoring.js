
let availableMetrics = [];
let activeMetrics = [];
let templatesData = {};

// Fetch available metrics from the same endpoint used by scouting
async function loadMetrics() {
    try {
        const res = await fetch("/api/scoring/metrics?_t=" + new Date().getTime());
        if (res.ok) {
            const data = await res.json();
            if (data.metrics && data.metrics.length > 0) {
                availableMetrics = data.metrics;
                populateMetricSelect();
            }
            // Initialize smart competition filter
            window.smartChoices = await initSmartCompetitionFilter('smart-competitions');
            
            // Populate continents
            if (data.continents) {
                const contSelect = document.getElementById('continent');
                data.continents.forEach(cont => {
                    const opt = document.createElement('option');
                    opt.value = cont;
                    opt.textContent = cont;
                    contSelect.appendChild(opt);
                });
                
                window.continentChoices = new Choices(contSelect, {
                    removeItemButton: true,
                    searchEnabled: false,
                    placeholderValue: 'Select Continents...',
                    itemSelectText: '',
                    shouldSort: false
                });
            }

            // Populate nationalities
            if (data.nationalities) {
                const natSelect = document.getElementById('nationality');
                data.nationalities.forEach(nat => {
                    const opt = document.createElement('option');
                    opt.value = nat;
                    opt.textContent = nat;
                    natSelect.appendChild(opt);
                });
                
                window.nationalityChoices = new Choices(natSelect, {
                    removeItemButton: true,
                    searchEnabled: true,
                    placeholderValue: 'Select Nationalities...',
                    itemSelectText: '',
                    shouldSort: true
                });
            }

            // Populate seasons
            if (data.seasons) {
                const seasonSelect = document.getElementById('season');
                if (seasonSelect) {
                    data.seasons.forEach(s => {
                        const opt = document.createElement('option');
                        opt.value = s;
                        opt.textContent = s;
                        seasonSelect.appendChild(opt);
                    });
                    
                    window.seasonChoices = new Choices(seasonSelect, {
                        removeItemButton: true,
                        searchEnabled: true,
                        placeholderValue: 'Select Seasons...',
                        itemSelectText: '',
                        shouldSort: false
                    });
                }
            }
        }
    } catch (e) {
        console.error("Error loading metrics:", e);
    }
}

async function loadTemplates() {
    try {
        const res = await fetch("/api/templates");
        if (res.ok) {
            const data = await res.json();
            templatesData = data.templates;
            populateTemplateSelect();
        }
    } catch (e) {
        console.error("Error loading templates:", e);
    }
}

function populateMetricSelect() {
    const select = document.getElementById("metric-select");
    availableMetrics.forEach(m => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        select.appendChild(opt);
    });
    
    new Choices(select, { searchEnabled: true, itemSelectText: "" });
}


let templateSelectChoice = null;

function populateTemplateSelect() {
    const select = document.getElementById('template-select');
    
    // Initialize Choices for template-select if not already done
    if (!templateSelectChoice) {
        templateSelectChoice = new Choices(select, {
            searchEnabled: true,
            itemSelectText: '',
            shouldSort: false
        });
    }

    const choicesArray = [{
        value: '',
        label: '-- Custom (No Template) --',
        selected: true
    }];

    Object.keys(templatesData).forEach(pos => {
        const group = {
            label: pos,
            id: pos,
            disabled: false,
            choices: templatesData[pos].map(t => ({ value: t.name, label: t.name }))
        };
        choicesArray.push(group);
    });

    templateSelectChoice.setChoices(choicesArray, 'value', 'label', true);
}


function renderActiveMetrics() {
    const container = document.getElementById("metrics-list");
    container.innerHTML = "";
    
    activeMetrics.forEach((m, idx) => {
        const div = document.createElement("div");
        div.className = "metric-item";
        
        div.innerHTML = `
            <div class="metric-header">
                <span class="metric-name">${m.name}</span>
                <button class="metric-remove" onclick="removeMetric(${idx})">&times;</button>
            </div>
            <div class="weight-slider-container" style="display: flex; align-items: center; gap: 10px;">
                <span style="font-size: 0.75rem; color: var(--text-muted)">Weight:</span>
                <input type="range" class="weight-slider" min="1" max="100" step="1" value="${m.weight}" onchange="updateWeight(${idx}, this.value)" style="flex: 1;">
                <input type="number" class="form-control" value="${m.weight}" min="1" max="100" style="width: 55px; padding: 4px; text-align: right;" onchange="updateWeight(${idx}, this.value)">
                <span style="font-size: 0.8rem; color: var(--text-muted)">%</span>
            </div>
        `;
        container.appendChild(div);
    });
}

function removeMetric(idx) {
    activeMetrics.splice(idx, 1);
    renderActiveMetrics();
}

window.updateWeight = function(idx, val) {
    activeMetrics[idx].weight = parseInt(val);
    renderActiveMetrics();
};

document.getElementById("add-metric-btn").addEventListener("click", () => {
    const select = document.getElementById("metric-select");
    const metricName = select.value;
    
    if (metricName && !activeMetrics.find(m => m.name === metricName)) {
        activeMetrics.push({ name: metricName, weight: 10 });
        renderActiveMetrics();
    }
});

document.getElementById("calc-btn").addEventListener("click", async () => {
    if (activeMetrics.length === 0) {
        alert("Please add at least one metric to calculate a score.");
        return;
    }
    
    const btn = document.getElementById("calc-btn");
    btn.textContent = "Calculating...";
    btn.disabled = true;
    
    // Get selected positions
    const posSelect = document.getElementById("pos-group");
    const selectedPositions = Array.from(posSelect.selectedOptions).map(opt => opt.value);
    
    // Get selected competitions
    const smartSelect = document.getElementById("smart-competitions");
    const selectedTags = Array.from(smartSelect.selectedOptions).map(opt => opt.value);
    const selectedComps = resolveSmartCompetitions(selectedTags);
    
    const contSelect = document.getElementById('continent');
    const selectedContinents = Array.from(contSelect?.selectedOptions || []).map(opt => opt.value);
    
    const natSelect = document.getElementById('nationality');
    const selectedNationalities = Array.from(natSelect?.selectedOptions || []).map(opt => opt.value);
    
    const seasonSelect = document.getElementById('season');
    const selectedSeasons = Array.from(seasonSelect?.selectedOptions || []).map(opt => opt.value);
    
    const minMinsVal = parseInt(document.getElementById("min-mins").value);
    const maxMinsVal = parseInt(document.getElementById("max-mins").value);
    const minAgeVal = parseInt(document.getElementById("min-age").value);
    const maxAgeVal = parseInt(document.getElementById("max-age").value);
    const minHeightVal = parseInt(document.getElementById("min-height").value);
    const maxHeightVal = parseInt(document.getElementById("max-height").value);
    const maxContractYearVal = parseInt(document.getElementById("max-contract").value);
    
    const payload = {
        position_group: selectedPositions.length > 0 ? selectedPositions : ["All"],
        min_minutes: isNaN(minMinsVal) ? 0 : minMinsVal,
        max_minutes: isNaN(maxMinsVal) ? null : maxMinsVal,
        min_age: isNaN(minAgeVal) ? 15 : minAgeVal,
        max_age: isNaN(maxAgeVal) ? 45 : maxAgeVal,
        min_height: isNaN(minHeightVal) ? 0 : minHeightVal,
        max_height: isNaN(maxHeightVal) ? 220 : maxHeightVal,
        max_contract_year: isNaN(maxContractYearVal) ? null : maxContractYearVal,
        preferred_foot: document.getElementById("preferred-foot") ? document.getElementById("preferred-foot").value : "All",
        competition: selectedComps.length > 0 ? selectedComps : ["All"],
        min_score: parseFloat(document.getElementById("min-score").value) || 0,
        limit: parseInt(document.getElementById("limit-results").value) || 100,
        zscore_mode: document.getElementById("zscore-mode").value,
        scoring_model: document.getElementById("scoring-model-select")?.value || "dynamic",
        apply_league_coeff: document.getElementById("apply-coeff").checked,
        coeff_penalty: parseFloat(document.getElementById("coeff-penalty-slider")?.value || 1.0),
        metrics: activeMetrics.map(m => ({ metric: m.name, weight: m.weight }))
    };
    
    if (selectedContinents.length > 0) payload.continents = selectedContinents;
    if (selectedNationalities.length > 0) payload.nationalities = selectedNationalities;
    if (selectedSeasons.length > 0) payload.seasons = selectedSeasons;
    
    try {
        const tbody = document.getElementById("table-body");
        tbody.innerHTML = '';
        for(let i=0; i<10; i++) {
            tbody.innerHTML += `<tr><td colspan="15"><div class="skeleton"></div></td></tr>`;
        }
        
        const res = await fetch("/api/scoring/calculate", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        
        if (res.ok) {
            const data = await res.json();
            renderTable(data.results);
        } else {
            alert("Error calculating score");
        }
    } catch (e) {
        console.error(e);
        alert("Error connecting to server");
    } finally {
        btn.textContent = "Calculate Rankings";
        btn.disabled = false;
    }
});

let currentSortColumn = "Total Score";
let currentSortAsc = false;
let currentResults = [];

function renderTable(data) {
    currentResults = data;
    const thead = document.getElementById("table-head");
    const tbody = document.getElementById("table-body");
    
    // Helper for sortable th
    const getTh = (label, key) => {
        let arrow = "";
        if (currentSortColumn === key) {
            arrow = currentSortAsc ? " <span style='color:var(--primary)'>↑</span>" : " <span style='color:var(--primary)'>↓</span>";
        }
        return `<th style="cursor: pointer; user-select: none;" onclick="window.sortTable('${key}')">${label}${arrow}</th>`;
    };

    let headHtml = `
        <th>Rank</th>
        ${getTh('Player', 'Player')}
        ${getTh('Team', 'Team')}
        ${getTh('Season', 'Season')}
        ${getTh('League', 'Competition')}
        ${getTh('Age', 'Age')}
        ${getTh('Foot', 'Foot')}
        ${getTh('Contract', 'Contract expires')}
        ${getTh('Height', 'Height')}
        ${getTh('Mins', 'Minutes played')}
        ${document.getElementById("apply-coeff").checked ? getTh('Coeff.', 'Coefficient') : ''}
        ${getTh('Score', 'Total Score')}
    `;
    
    activeMetrics.forEach(m => {
        headHtml += getTh(m.name, m.name);
    });
    thead.innerHTML = headHtml;
    
    tbody.innerHTML = "";
    
    if (data.length === 0) {
        tbody.innerHTML = `<tr><td colspan="${8 + activeMetrics.length}" style="text-align: center; color: var(--text-muted); padding: 40px;">No players found matching these criteria.</td></tr>`;
        return;
    }
    
    data.forEach((p, index) => {
        const tr = document.createElement("tr");
        tr.className = "premium-row";
        const encodedTeam = p.Team ? encodeURIComponent(p.Team) : '';
        const encodedSeason = p.Season ? encodeURIComponent(p.Season) : '';
        const url = `report.html?id=${p["Wyscout id"]}&team=${encodedTeam}&season=${encodedSeason}`;
        
        let rowHtml = `
            <td>#${index + 1}</td>
            <td>
                <div class="player-info">
                    ${p["Team logo"] ? `<img src="${p["Team logo"]}" class="player-img">` : ''}
                    <div>
                        <div class="player-name">
                            <a href="${url}" target="_blank" style="color: white; text-decoration: none;">${p.Player}</a>
                        </div>
                        <div class="player-team">${p.Position || 'Unknown'}</div>
                    </div>
                </div>
            </td>
            <td>${p.Team || '-'}</td>
            <td>${p.Season || '-'}</td>
            <td>${p.Competition || '-'}</td>
            <td>${p.Age || '-'}</td>
            <td style="text-transform: capitalize;">${p.Foot || '-'}</td>
            <td>${p["Contract expires"] ? p["Contract expires"].substring(0, 4) : '-'}</td>
            <td>${p.Height || '-'}</td>
            <td>${p["Minutes played"] || 0}</td>
            ${document.getElementById("apply-coeff").checked ? `<td style="color: var(--text-muted); font-size: 0.85rem;">${p.Coefficient ? p.Coefficient.toFixed(2) : '1.00'}</td>` : ''}
            <td class="score-cell">${p["Total Score"] ? p["Total Score"].toFixed(1) : '0.0'}</td>
        `;
        
        activeMetrics.forEach(m => {
            const raw = p[m.name] !== undefined ? p[m.name].toFixed(2) : '-';
            const score = p[`${m.name}_score`] !== undefined ? p[`${m.name}_score`].toFixed(0) : '-';
            rowHtml += `
                <td>
                    <div style="display: flex; flex-direction: column; align-items: center;">
                        <span style="font-weight: bold;">${raw}</span>
                        <span style="font-size: 0.75rem; color: var(--text-muted);">S: ${score}</span>
                    </div>
                </td>`;
        });
        
        tr.innerHTML = rowHtml;
        tbody.appendChild(tr);
    });
}

// --- Save Profile Modal Logic ---
document.getElementById('save-profile-btn').addEventListener('click', () => {
    if (activeMetrics.length === 0) {
        alert('Please add at least one metric to save a profile.');
        return;
    }
    document.getElementById('save-modal').style.display = 'flex';
});

document.getElementById('cancel-save-btn').addEventListener('click', () => {
    document.getElementById('save-modal').style.display = 'none';
});

document.getElementById('confirm-save-btn').addEventListener('click', async () => {
    const groupName = document.getElementById('save-group-name').value.trim();
    const profileName = document.getElementById('save-profile-name').value.trim();
    
    if (!groupName || !profileName) {
        alert('Please enter both a Group Name and a Profile Name.');
        return;
    }
    
    const payload = {
        group_name: groupName,
        profile_name: profileName,
        metrics: activeMetrics.map(m => ({ metric: m.name, weight: m.weight }))
    };
    
    try {
        const btn = document.getElementById('confirm-save-btn');
        btn.textContent = 'Saving...';
        btn.disabled = true;
        
        const res = await fetch('/api/templates/save', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        
        if (res.ok) {
            alert('Profile saved successfully!');
            document.getElementById('save-modal').style.display = 'none';
            // Reload templates so it shows up in the dropdown immediately
            await loadTemplates();
        } else {
            alert('Failed to save profile.');
        }
    } catch (e) {
        console.error(e);
        alert('Error saving profile.');
    } finally {
        const btn = document.getElementById('confirm-save-btn');
        btn.textContent = 'Save';
        btn.disabled = false;
    }
});

// Init
document.addEventListener("DOMContentLoaded", () => {
    loadMetrics();
    loadTemplates();
    
    // Initialize position group with Choices
    new Choices(document.getElementById("pos-group"), { removeItemButton: true, itemSelectText: "", shouldSort: false });
});



// Coeff Slider UI Logic
const applyCoeffCheckbox = document.getElementById('apply-coeff');
const coeffSliderContainer = document.getElementById('coeff-slider-container');
const coeffPenaltySlider = document.getElementById('coeff-penalty-slider');
const coeffSliderVal = document.getElementById('coeff-slider-val');

if (applyCoeffCheckbox && coeffSliderContainer) {
    applyCoeffCheckbox.addEventListener('change', (e) => {
        coeffSliderContainer.style.display = e.target.checked ? 'block' : 'none';
    });
}
if (coeffPenaltySlider && coeffSliderVal) {
    coeffPenaltySlider.addEventListener('input', (e) => {
        coeffSliderVal.textContent = parseFloat(e.target.value).toFixed(1) + 'x';
    });
}



document.getElementById('template-select').addEventListener('change', (e) => {
    const templateName = e.target.value;
    if (!templateName) {
        activeMetrics = [];
        renderActiveMetrics();
        return;
    }

    // Find template in templatesData
    let foundTemplate = null;
    for (const posGroup of Object.keys(templatesData)) {
        const match = templatesData[posGroup].find(t => t.name === templateName);
        if (match) {
            foundTemplate = match;
            break;
        }
    }

    if (foundTemplate) {
        activeMetrics = foundTemplate.metrics.map(m => ({
            name: m.metric,
            weight: m.weight
        }));
        renderActiveMetrics();
    }
});

const roleThresholds = {
    "Balanced Keeper": "ALL: Top 1% (59.0) | Top 5% (39.9) | Med (7.7)\nBIG 5: Top 1% (82.1) | Top 5% (68.7) | Med (45.2)\nU21: Top 1% (41.7) | Top 5% (25.0) | Med (3.1)",
    "Pure Shot-Stopper": "ALL: Top 1% (67.7) | Top 5% (46.1) | Med (7.7)\nBIG 5: Top 1% (87.6) | Top 5% (79.4) | Med (44.1)\nU21: Top 1% (49.2) | Top 5% (30.7) | Med (3.3)",
    "Distributor": "ALL: Top 1% (58.0) | Top 5% (39.3) | Med (7.7)\nBIG 5: Top 1% (79.6) | Top 5% (73.2) | Med (44.3)\nU21: Top 1% (41.7) | Top 5% (25.2) | Med (3.2)",
    "Sweeping Goalkeeper": "ALL: Top 1% (64.0) | Top 5% (43.4) | Med (7.5)\nBIG 5: Top 1% (87.8) | Top 5% (79.0) | Med (44.3)\nU21: Top 1% (46.2) | Top 5% (28.1) | Med (3.1)",
    "Translatable Core GK": "ALL: Top 1% (70.2) | Top 5% (47.6) | Med (7.6)\nBIG 5: Top 1% (93.5) | Top 5% (79.0) | Med (43.6)\nU21: Top 1% (51.3) | Top 5% (32.0) | Med (3.3)",
    "Balanced CB": "ALL: Top 1% (60.8) | Top 5% (41.5) | Med (8.0)\nBIG 5: Top 1% (83.0) | Top 5% (73.6) | Med (45.4)\nU21: Top 1% (47.5) | Top 5% (28.3) | Med (3.2)",
    "Set-Piece CB": "ALL: Top 1% (74.9) | Top 5% (49.3) | Med (7.5)\nBIG 5: Top 1% (90.0) | Top 5% (81.2) | Med (44.8)\nU21: Top 1% (56.7) | Top 5% (32.8) | Med (2.9)",
    "Defensive CB": "ALL: Top 1% (64.7) | Top 5% (44.4) | Med (7.9)\nBIG 5: Top 1% (85.1) | Top 5% (77.9) | Med (46.1)\nU21: Top 1% (49.4) | Top 5% (29.0) | Med (3.2)",
    "Wide CB": "ALL: Top 1% (66.6) | Top 5% (44.5) | Med (7.6)\nBIG 5: Top 1% (89.6) | Top 5% (78.5) | Med (43.1)\nU21: Top 1% (51.9) | Top 5% (30.7) | Med (3.2)",
    "Ball Playing CB": "ALL: Top 1% (66.2) | Top 5% (44.4) | Med (7.7)\nBIG 5: Top 1% (87.3) | Top 5% (77.4) | Med (44.3)\nU21: Top 1% (50.0) | Top 5% (28.3) | Med (3.2)",
    "Hybrid CB": "ALL: Top 1% (71.7) | Top 5% (48.1) | Med (7.6)\nBIG 5: Top 1% (91.1) | Top 5% (82.1) | Med (43.2)\nU21: Top 1% (59.3) | Top 5% (32.6) | Med (3.2)",
    "Wingback": "ALL: Top 1% (70.6) | Top 5% (45.4) | Med (7.3)\nBIG 5: Top 1% (92.1) | Top 5% (81.5) | Med (42.8)\nU21: Top 1% (61.9) | Top 5% (34.7) | Med (3.6)",
    "Attacking FB": "ALL: Top 1% (74.8) | Top 5% (49.0) | Med (7.2)\nBIG 5: Top 1% (94.3) | Top 5% (82.3) | Med (42.5)\nU21: Top 1% (65.8) | Top 5% (36.5) | Med (3.5)",
    "Inverted FB": "ALL: Top 1% (61.1) | Top 5% (40.5) | Med (7.8)\nBIG 5: Top 1% (88.1) | Top 5% (73.9) | Med (44.1)\nU21: Top 1% (42.8) | Top 5% (24.8) | Med (3.5)",
    "Defensive FB": "ALL: Top 1% (57.5) | Top 5% (39.7) | Med (8.0)\nBIG 5: Top 1% (81.7) | Top 5% (74.3) | Med (43.3)\nU21: Top 1% (46.2) | Top 5% (28.0) | Med (3.7)",
    "Two-Way Fullback": "ALL: Top 1% (60.6) | Top 5% (41.5) | Med (7.8)\nBIG 5: Top 1% (86.3) | Top 5% (76.1) | Med (44.0)\nU21: Top 1% (44.9) | Top 5% (27.3) | Med (3.7)",
    "Second Striker": "ALL: Top 1% (90.1) | Top 5% (67.4) | Med (6.3)\nBIG 5: Top 1% (99.5) | Top 5% (92.7) | Med (36.8)\nU21: Top 1% (87.3) | Top 5% (58.4) | Med (3.5)",
    "Classic 10": "ALL: Top 1% (82.8) | Top 5% (58.5) | Med (6.9)\nBIG 5: Top 1% (96.9) | Top 5% (88.8) | Med (39.3)\nU21: Top 1% (74.3) | Top 5% (44.6) | Med (3.5)",
    "Advanced Playmaker": "ALL: Top 1% (78.7) | Top 5% (52.8) | Med (7.3)\nBIG 5: Top 1% (97.3) | Top 5% (83.8) | Med (41.6)\nU21: Top 1% (60.7) | Top 5% (34.0) | Med (3.3)",
    "Progressive Midfielder": "ALL: Top 1% (72.9) | Top 5% (47.9) | Med (7.7)\nBIG 5: Top 1% (96.9) | Top 5% (81.8) | Med (42.4)\nU21: Top 1% (55.1) | Top 5% (31.5) | Med (3.3)",
    "Box-to-Box Midfielder": "ALL: Top 1% (54.4) | Top 5% (37.6) | Med (8.4)\nBIG 5: Top 1% (78.2) | Top 5% (68.4) | Med (44.2)\nU21: Top 1% (46.5) | Top 5% (27.6) | Med (3.6)",
    "Deep-Lying Playmaker": "ALL: Top 1% (72.8) | Top 5% (48.0) | Med (7.7)\nBIG 5: Top 1% (94.7) | Top 5% (83.4) | Med (42.1)\nU21: Top 1% (53.1) | Top 5% (29.5) | Med (3.2)",
    "Possession Enabler": "ALL: Top 1% (76.3) | Top 5% (56.3) | Med (8.8)\nBIG 5: Top 1% (92.2) | Top 5% (85.9) | Med (47.6)\nU21: Top 1% (64.6) | Top 5% (41.1) | Med (4.1)",
    "Number 6": "ALL: Top 1% (66.2) | Top 5% (46.3) | Med (8.3)\nBIG 5: Top 1% (85.7) | Top 5% (78.5) | Med (46.5)\nU21: Top 1% (54.6) | Top 5% (32.6) | Med (3.7)",
    "Holding Mid": "ALL: Top 1% (72.1) | Top 5% (49.7) | Med (7.9)\nBIG 5: Top 1% (95.3) | Top 5% (83.8) | Med (44.5)\nU21: Top 1% (56.2) | Top 5% (32.3) | Med (3.4)",
    "Midfield Anchor": "ALL: Top 1% (66.2) | Top 5% (45.2) | Med (8.0)\nBIG 5: Top 1% (87.2) | Top 5% (78.9) | Med (44.1)\nU21: Top 1% (55.1) | Top 5% (32.7) | Med (3.8)",
    "Ball-Winning Midfielder": "ALL: Top 1% (75.6) | Top 5% (52.5) | Med (7.8)\nBIG 5: Top 1% (93.4) | Top 5% (86.0) | Med (43.7)\nU21: Top 1% (67.3) | Top 5% (41.3) | Med (4.1)",
    "Mezzala": "ALL: Top 1% (68.1) | Top 5% (44.1) | Med (7.5)\nBIG 5: Top 1% (92.2) | Top 5% (81.1) | Med (39.9)\nU21: Top 1% (61.6) | Top 5% (35.0) | Med (3.8)",
    "Wide Playmaker": "ALL: Top 1% (77.6) | Top 5% (52.2) | Med (7.4)\nBIG 5: Top 1% (93.1) | Top 5% (83.8) | Med (44.1)\nU21: Top 1% (64.0) | Top 5% (34.4) | Med (3.7)",
    "Inside Forward": "ALL: Top 1% (75.4) | Top 5% (51.3) | Med (7.7)\nBIG 5: Top 1% (93.2) | Top 5% (79.5) | Med (41.6)\nU21: Top 1% (72.5) | Top 5% (41.0) | Med (4.0)",
    "Inverted Winger": "ALL: Top 1% (74.5) | Top 5% (49.8) | Med (7.8)\nBIG 5: Top 1% (91.3) | Top 5% (79.8) | Med (42.4)\nU21: Top 1% (68.6) | Top 5% (38.4) | Med (4.0)",
    "Traditional Winger": "ALL: Top 1% (74.7) | Top 5% (50.0) | Med (7.7)\nBIG 5: Top 1% (90.5) | Top 5% (85.0) | Med (42.0)\nU21: Top 1% (67.1) | Top 5% (39.1) | Med (4.0)",
    "Big Team Winger": "ALL: Top 1% (54.6) | Top 5% (36.9) | Med (8.3)\nBIG 5: Top 1% (78.5) | Top 5% (72.5) | Med (42.7)\nU21: Top 1% (52.2) | Top 5% (30.6) | Med (4.3)",
    "Defensive Winger": "ALL: Top 1% (62.5) | Top 5% (40.1) | Med (8.3)\nBIG 5: Top 1% (83.2) | Top 5% (77.6) | Med (42.4)\nU21: Top 1% (52.7) | Top 5% (33.8) | Med (4.6)",
    "Wide Target Man": "ALL: Top 1% (70.4) | Top 5% (47.3) | Med (7.6)\nBIG 5: Top 1% (94.0) | Top 5% (78.1) | Med (40.2)\nU21: Top 1% (60.2) | Top 5% (36.8) | Med (4.0)",
    "Link-Up Striker": "ALL: Top 1% (73.0) | Top 5% (48.1) | Med (7.4)\nBIG 5: Top 1% (97.0) | Top 5% (87.3) | Med (42.9)\nU21: Top 1% (58.0) | Top 5% (32.5) | Med (3.4)",
    "Pressing Striker": "ALL: Top 1% (60.3) | Top 5% (40.0) | Med (7.7)\nBIG 5: Top 1% (84.3) | Top 5% (75.4) | Med (42.9)\nU21: Top 1% (54.0) | Top 5% (32.9) | Med (3.8)",
    "Transitional Striker": "ALL: Top 1% (71.1) | Top 5% (46.4) | Med (7.4)\nBIG 5: Top 1% (95.5) | Top 5% (84.7) | Med (42.5)\nU21: Top 1% (64.0) | Top 5% (39.7) | Med (3.7)",
    "Playmaking Striker": "ALL: Top 1% (87.4) | Top 5% (56.3) | Med (6.6)\nBIG 5: Top 1% (98.8) | Top 5% (92.0) | Med (37.0)\nU21: Top 1% (70.6) | Top 5% (36.7) | Med (3.1)",
    "Poacher": "ALL: Top 1% (70.8) | Top 5% (48.0) | Med (7.7)\nBIG 5: Top 1% (92.6) | Top 5% (84.3) | Med (42.6)\nU21: Top 1% (61.6) | Top 5% (33.8) | Med (3.3)",
    "Target Man": "ALL: Top 1% (68.1) | Top 5% (44.9) | Med (7.5)\nBIG 5: Top 1% (86.9) | Top 5% (80.5) | Med (42.5)\nU21: Top 1% (59.0) | Top 5% (32.1) | Med (3.3)",
    "Complete Striker": "ALL: Top 1% (60.7) | Top 5% (40.3) | Med (7.9)\nBIG 5: Top 1% (87.9) | Top 5% (80.8) | Med (42.2)\nU21: Top 1% (54.4) | Top 5% (29.1) | Med (3.4)",
    "Shadow Striker": "ALL: Top 1% (59.5) | Top 5% (39.3) | Med (7.8)\nBIG 5: Top 1% (84.9) | Top 5% (76.5) | Med (42.9)\nU21: Top 1% (48.9) | Top 5% (28.4) | Med (3.4)"
};

// Tooltip Logic
const roleDescriptions = {
    "Balanced Keeper": "A well-rounded goalkeeper capable of standard shot-stopping and basic distribution.",
    "Pure Shot-Stopper": "Specializes in reflexes and preventing goals from high-quality chances.",
    "Distributor": "Focuses on initiating attacks and maintaining possession from the back.",
    "Sweeping Goalkeeper": "Proactive in leaving the penalty area to clear danger and intercept through balls.",
    "Translatable Core GK": "A goalkeeper with a highly translatable profile across different leagues.",
    "Balanced CB": "A standard central defender balancing physical duels with basic positioning.",
    "Set-Piece CB": "Dominant in the air, heavily involved in offensive and defensive set-pieces.",
    "Defensive CB": "A traditional, no-nonsense defender focused solely on stopping the opposition.",
    "Wide CB": "Comfortable defending in wider areas, often used in a back three.",
    "Ball Playing CB": "Comfortable in possession, tasked with breaking lines and starting attacks.",
    "Hybrid CB": "Versatile defender capable of playing multiple roles effectively.",
    "Wingback": "Provides width and attacking threat while maintaining defensive duties.",
    "Attacking FB": "Highly offensive full-back who frequently overlaps and delivers crosses.",
    "Inverted FB": "Full-back who drifts centrally into midfield to create overloads.",
    "Defensive FB": "Full-back primarily focused on defensive solidity and winning 1v1 duels.",
    "Two-Way Fullback": "Balances offensive contributions with defensive reliability seamlessly.",
    "Holding Midfielder": "Anchors the midfield, breaking up play and protecting the defense.",
    "Deep-Lying Playmaker": "Operates from deep to dictate the tempo and orchestrate attacks.",
    "Box-to-Box": "Energetic midfielder contributing equally in both penalty areas.",
    "Advanced Playmaker": "Creative hub operating higher up the pitch to unlock defenses.",
    "Ball-Winning Midfielder": "Aggressive presser tasked with recovering possession quickly.",
    "Mezzala": "A central midfielder who operates in the half-spaces and wide areas.",
    "Classic 10": "Traditional attacking midfielder focused on assists and chance creation.",
    "Shadow Striker": "Attacking midfielder who aggressively attacks the box for goalscoring opportunities.",
    "Traditional Winger": "Stays wide to stretch the defense and deliver crosses into the box.",
    "Inside Forward": "Starts wide but cuts inside to shoot or create centrally.",
    "Wide Playmaker": "Operates from the flank but drifts inside to dictate play and create.",
    "Target Man": "Physical striker adept at holding up play and winning aerial duels.",
    "Poacher": "Predatory striker who relies on off-the-ball movement and finishing inside the box.",
    "Complete Forward": "A versatile striker who combines physical presence, technical ability, and goalscoring.",
    "False 9": "Striker who drops deep into midfield to link play and confuse defenders.",
    "Pressing Forward": "Highly energetic striker leading the first line of defense off the ball."
};

function formatRoleThresholds(dataStr) {
    const lines = dataStr.split('\n');
    let html = '<table style="width:100%; border-collapse: collapse; margin-top: 10px; font-size: 0.9rem;">';
    html += '<tr style="border-bottom: 1px solid rgba(255,255,255,0.2);"><th style="text-align:left; padding: 5px;">Dataset</th><th style="text-align:center; padding: 5px;">Top 1%</th><th style="text-align:center; padding: 5px;">Top 5%</th><th style="text-align:center; padding: 5px;">Median</th></tr>';
    
    lines.forEach(line => {
        const parts = line.split(': ');
        if (parts.length < 2) return;
        const group = parts[0];
        const values = parts[1].split(' | ').map(v => v.match(/\((.*?)\)/)?.[1] || '-');
        
        html += `<tr style="border-bottom: 1px solid rgba(255,255,255,0.1);">
            <td style="padding: 5px; font-weight: bold; color: var(--accent-secondary);">${group}</td>
            <td style="text-align:center; padding: 5px;">${values[0]}</td>
            <td style="text-align:center; padding: 5px;">${values[1]}</td>
            <td style="text-align:center; padding: 5px;">${values[2]}</td>
        </tr>`;
    });
    html += '</table>';
    return html;
}

const roleInfoIcon = document.getElementById("role-info-icon");
if (roleInfoIcon) {
    const tooltip = document.createElement("div");
    tooltip.style.position = "absolute";
    tooltip.style.background = "rgba(10, 15, 20, 0.98)";
    tooltip.style.border = "1px solid var(--accent-secondary)";
    tooltip.style.padding = "20px";
    tooltip.style.borderRadius = "8px";
    tooltip.style.color = "white";
    tooltip.style.fontSize = "1rem";
    tooltip.style.pointerEvents = "none";
    tooltip.style.display = "none";
    tooltip.style.zIndex = "10000";
    tooltip.style.boxShadow = "0 8px 24px rgba(0,0,0,0.8)";
    tooltip.style.whiteSpace = "normal";
    tooltip.style.minWidth = "300px";
    document.body.appendChild(tooltip);

    roleInfoIcon.addEventListener("mouseenter", (e) => {
        const selectEl = document.getElementById("template-select");
        if (selectEl && selectEl.value) {
            const roleName = selectEl.options[selectEl.selectedIndex].text;
            if (roleThresholds[roleName]) {
                const desc = roleDescriptions[roleName] || "";
                tooltip.innerHTML = `
                    <strong style="color: var(--accent-secondary); font-size: 1.15rem; display: block; margin-bottom: 5px;">${roleName}</strong>
                    <p style="font-size: 0.85rem; color: #ccc; margin-top: 0; margin-bottom: 12px; font-style: italic; border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 10px;">${desc}</p>
                    ${formatRoleThresholds(roleThresholds[roleName])}
                `;
                const rect = roleInfoIcon.getBoundingClientRect();
                tooltip.style.left = (rect.right + 10) + "px";
                tooltip.style.top = rect.top + "px";
                tooltip.style.display = "block";
            }
        }
    });
    roleInfoIcon.addEventListener("mouseleave", () => {
        tooltip.style.display = "none";
    });
}

// Table Sorting Logic
window.sortTable = function(column) {
    if (currentSortColumn === column) {
        currentSortAsc = !currentSortAsc;
    } else {
        currentSortColumn = column;
        currentSortAsc = false;
    }
    
    const data = [...currentResults];
    data.sort((a, b) => {
        let valA = a[column];
        let valB = b[column];
        
        if (valA == null) valA = '';
        if (valB == null) valB = '';
        
        // Always place null/empty at the bottom
        if (valA === '' && valB !== '') return 1;
        if (valB === '' && valA !== '') return -1;
        if (valA === '' && valB === '') return 0;
        
        const numA = parseFloat(valA);
        const numB = parseFloat(valB);
        
        if (!isNaN(numA) && !isNaN(numB)) {
            return currentSortAsc ? numA - numB : numB - numA;
        }
        
        const strA = String(valA).toLowerCase();
        const strB = String(valB).toLowerCase();
        
        if (strA < strB) return currentSortAsc ? -1 : 1;
        if (strA > strB) return currentSortAsc ? 1 : -1;
        return 0;
    });
    
    renderTable(data);
};

