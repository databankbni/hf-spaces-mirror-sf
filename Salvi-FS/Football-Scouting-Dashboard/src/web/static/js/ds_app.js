document.addEventListener('DOMContentLoaded', async () => {
    let globalData = [];
    let currentSortCol = null;
    let currentSortAsc = false;
    let availableMetrics = [];
    let currentMetrics = [];
    let currentCalcMode = 'Percentile';

    // 1. Fetch metadata to populate dropdowns
    try {
        const res = await fetch('/api/datascouting/metadata');
        if (res.ok) {
            const data = await res.json();
            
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
                    shouldSort: false
                });
            }

            // Populate positions
            const posSelect = document.getElementById('position-group');
            data.position_groups.forEach(pos => {
                const opt = document.createElement('option');
                opt.value = pos;
                opt.textContent = pos;
                posSelect.appendChild(opt);
            });
            
            window.positionChoices = new Choices(posSelect, {
                removeItemButton: true,
                searchEnabled: false,
                placeholderValue: 'Select Positions...',
                shouldSort: false
            });

            availableMetrics = data.metrics;
            const metricSelector = document.getElementById('metric-selector');
            data.metrics.forEach(m => {
                const opt = document.createElement('option');
                opt.value = m;
                opt.textContent = m;
                metricSelector.appendChild(opt);
            });
            
            window.metricChoices = new Choices(metricSelector, {
                removeItemButton: false,
                searchEnabled: true,
                placeholderValue: 'Select a Metric...',
                shouldSort: false,
                itemSelectText: ''
            });

            // Restore state if exists, otherwise add default metrics
            const stateStr = localStorage.getItem('scouting_state');
            if (stateStr) {
                restoreState(JSON.parse(stateStr));
            } else {
                addMetricRow(availableMetrics.includes('Goals per 90') ? 'Goals per 90' : availableMetrics[0]);
                addMetricRow(availableMetrics.includes('npxG per 90') ? 'npxG per 90' : availableMetrics[1]);
                document.getElementById('btn-search').click();
            }
        }
    } catch (err) {
        console.error("Error fetching metadata:", err);
    }

    // Metric Builder Logic
    document.getElementById('btn-add-metric').addEventListener('click', () => {
        const val = document.getElementById('metric-selector').value;
        if (val) {
            // Prevent duplicates
            const existing = document.querySelector(`.metric-name-val[data-metric="${val}"]`);
            if (!existing) {
                addMetricRow(val);
            } else {
                alert('This metric is already in the list!');
            }
        }
    });

    function addMetricRow(metricName) {
        const container = document.getElementById('active-metrics');
        const rowId = 'metric-row-' + Date.now();
        
        const div = document.createElement('div');
        div.id = rowId;
        div.style.display = 'flex';
        div.style.gap = '10px';
        div.style.alignItems = 'center';
        div.style.background = 'rgba(0,0,0,0.2)';
        div.style.padding = '8px';
        div.style.borderRadius = '8px';
        div.style.border = '1px solid rgba(255,255,255,0.05)';

        // Name
        const nameSpan = document.createElement('span');
        nameSpan.textContent = metricName;
        nameSpan.style.flex = '1';
        nameSpan.style.fontSize = '0.85rem';
        nameSpan.dataset.metric = metricName;
        nameSpan.className = 'metric-name-val';

        // Type
        const typeSelect = document.createElement('select');
        typeSelect.className = 'search-input metric-type-val';
        typeSelect.style.width = '100px';
        typeSelect.style.padding = '4px 8px';
        typeSelect.innerHTML = '<option value="Raw">Raw</option><option value="Percentile">Pct</option><option value="Z-Score">Z-Score</option>';

        // Operator
        const opSelect = document.createElement('select');
        opSelect.className = 'search-input metric-op-val';
        opSelect.style.width = '60px';
        opSelect.style.padding = '4px 8px';
        opSelect.innerHTML = '<option value=">=">&ge;</option><option value="<=">&le;</option>';

        // Value
        const minInput = document.createElement('input');
        minInput.type = 'number';
        minInput.placeholder = 'Value';
        minInput.className = 'search-input metric-min-val';
        minInput.style.width = '80px';
        minInput.style.padding = '4px 8px';

        // Delete
        const delBtn = document.createElement('button');
        delBtn.textContent = 'X';
        delBtn.style.background = '#ef4444';
        delBtn.style.color = 'white';
        delBtn.style.border = 'none';
        delBtn.style.borderRadius = '4px';
        delBtn.style.padding = '4px 8px';
        delBtn.style.cursor = 'pointer';
        delBtn.onclick = () => document.getElementById(rowId).remove();

        div.appendChild(nameSpan);
        div.appendChild(typeSelect);
        div.appendChild(opSelect);
        div.appendChild(minInput);
        div.appendChild(delBtn);

        container.appendChild(div);
    }

    // 2. Handle Search Button
    document.getElementById('btn-search').addEventListener('click', async () => {
        const loading = document.getElementById('loading');
        const tableHead = document.getElementById('table-head');
        const tableBody = document.getElementById('table-body');
        
        loading.style.display = 'block';
        tableHead.innerHTML = '';
        tableBody.innerHTML = '';

        // Gather Metrics & Filters
        const activeRows = document.querySelectorAll('#active-metrics > div');
        const metrics = [];
        const metricFilters = [];

        activeRows.forEach(row => {
            const m = row.querySelector('.metric-name-val').dataset.metric;
            metrics.push(m);
            
            const minVal = row.querySelector('.metric-min-val').value;
            if (minVal !== '') {
                metricFilters.push({
                    metric: m,
                    min: parseFloat(minVal),
                    operator: row.querySelector('.metric-op-val').value,
                    type: row.querySelector('.metric-type-val').value
                });
            }
        });

        // Gather Leagues & Continents
        const smartSelect = document.getElementById('smart-competitions');
        const selectedTags = Array.from(smartSelect.selectedOptions).map(opt => opt.value);
        
        let selectedLeagues = [];
        if (selectedTags.length > 0) {
            if (typeof resolveSmartCompetitions === 'function') {
                selectedLeagues = resolveSmartCompetitions(selectedTags);
            } else {
                // Fallback just in case
                selectedLeagues = selectedTags.filter(t => t.startsWith('League:')).map(t => t.replace('League:', ''));
            }
        }
        
        const contSelect = document.getElementById('continent');
        const selectedContinents = Array.from(contSelect.selectedOptions).map(opt => opt.value);
        
        const natSelect = document.getElementById('nationality');
        const selectedNationalities = Array.from(natSelect.selectedOptions).map(opt => opt.value);

        currentMetrics = metrics;
        currentCalcMode = document.getElementById('calc-mode').value;

        const limitInput = document.getElementById('limit');

        const payload = {
            metrics: metrics,
            metric_filters: metricFilters,
            calc_mode: currentCalcMode,
            baseline_mode: document.getElementById('baseline-mode').value,
            min_minutes: parseInt(document.getElementById('min-minutes').value) || 0,
            max_minutes: parseInt(document.getElementById('max-minutes').value) || null,
            min_age: parseInt(document.getElementById('min-age').value) || 15,
            max_age: parseInt(document.getElementById('max-age').value) || 99,
            min_height: parseInt(document.getElementById('min-height').value) || 0,
            max_height: parseInt(document.getElementById('max-height').value) || 300,
            foot: document.getElementById('foot') ? document.getElementById('foot').value : "",
            contract_expires_before: document.getElementById('contract-expires') ? document.getElementById('contract-expires').value : "",
            limit: (limitInput && limitInput.value.trim() !== "") ? parseInt(limitInput.value, 10) : null
        };

        const selectedPositions = Array.from(document.getElementById('position-group').selectedOptions).map(o => o.value);
        if (selectedPositions.length > 0) payload.position_groups = selectedPositions;
        if (selectedLeagues.length > 0) payload.competitions = selectedLeagues;
        if (typeof selectedTags !== 'undefined' && selectedTags.length > 0) payload.competition_tags = selectedTags;
        if (selectedContinents.length > 0) payload.continents = selectedContinents;
        if (selectedNationalities.length > 0) payload.nationalities = selectedNationalities;

        // Save state
        localStorage.setItem('scouting_state', JSON.stringify(payload));

        try {
            const tbody = document.querySelector('tbody');
            if(tbody) {
                tbody.innerHTML = '';
                for(let i=0; i<10; i++) {
                    tbody.innerHTML += `<tr><td colspan="15"><div class="skeleton"></div></td></tr>`;
                }
            }

            const res = await fetch('/api/datascouting/table', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            if (res.ok) {
                const data = await res.json();
                globalData = data.results;
                renderTable(globalData);
            } else {
                alert("Error fetching data");
            }
        } catch (err) {
            console.error(err);
            alert("API connection failed.");
        } finally {
            loading.style.display = 'none';
        }
    });

    function renderTable(results) {
        const headTr = document.getElementById('table-head');
        const body = document.getElementById('table-body');
        
        headTr.innerHTML = '';
        body.innerHTML = '';

        if (!results || results.length === 0) {
            body.innerHTML = '<tr><td colspan="15" style="text-align:center">No players found.</td></tr>';
            return;
        }

        const cols = ['Player', 'Team', 'Season', 'Competition', 'Primary position', 'Age', 'Height', 'Minutes played', 'Foot', 'Contract expires'].concat(currentMetrics);
        
        // Render Head
        cols.forEach(c => {
            const th = document.createElement('th');
            th.textContent = c;
            
            // Show sort indicator
            if (currentSortCol === c) {
                th.textContent += currentSortAsc ? ' ↑' : ' ↓';
            }
            
            th.onclick = () => {
                if (currentSortCol === c) {
                    currentSortAsc = !currentSortAsc;
                } else {
                    currentSortCol = c;
                    currentSortAsc = false; // default desc
                }
                
                globalData.sort((a, b) => {
                    let valA = a[c];
                    let valB = b[c];
                    if (valA === null) valA = -999999;
                    if (valB === null) valB = -999999;
                    if (typeof valA === 'string') {
                        return currentSortAsc ? valA.localeCompare(valB) : valB.localeCompare(valA);
                    }
                    return currentSortAsc ? valA - valB : valB - valA;
                });
                
                renderTable(globalData);
            };
            headTr.appendChild(th);
        });
        const linkTh = document.createElement('th');
        linkTh.textContent = 'Profile';
        headTr.appendChild(linkTh);

        // Render Body
        results.forEach((row, i) => {
            const tr = document.createElement('tr');
            tr.className = "premium-row";
            
            cols.forEach(c => {
                const td = document.createElement('td');
                let val = row[c];
                
                if (val !== null && val !== undefined) {
                    if (currentMetrics.includes(c)) {
                        if (currentCalcMode === 'Percentile') {
                            val = Math.round(val);
                            if (val >= 90) td.className = 'val-elite';
                            else if (val >= 75) td.className = 'val-high';
                            else if (val <= 10) td.className = 'val-low';
                            else if (val <= 25) td.className = 'val-med'; // Yellow for < 25 but not < 10
                        } else if (currentCalcMode === 'Z-Score') {
                            val = val.toFixed(2);
                            if (val >= 1.5) td.className = 'val-elite';
                            else if (val >= 0.6) td.className = 'val-high';
                            else if (val <= -1.5) td.className = 'val-low';
                            else if (val <= -0.6) td.className = 'val-med';
                        } else {
                            val = typeof val === 'number' ? val.toFixed(2) : val;
                        }
                    }
                } else {
                    val = '-';
                }
                
                if (c === 'Player') {
                    // Render player name with team logo
                    td.innerHTML = '';
                    const logoUrl = row['Team logo'];
                    if (logoUrl) {
                        const img = document.createElement('img');
                        img.src = logoUrl;
                        img.style.cssText = 'width:20px;height:20px;object-fit:contain;margin-right:8px;vertical-align:middle;border-radius:2px;';
                        img.onerror = () => { img.style.display = 'none'; };
                        td.appendChild(img);
                    }
                    const nameSpan = document.createElement('span');
                    nameSpan.textContent = val;
                    nameSpan.style.verticalAlign = 'middle';
                    td.appendChild(nameSpan);
                } else {
                    td.textContent = val;
                }
                tr.appendChild(td);
            });

            // Action link
            const actionTd = document.createElement('td');
            const link = document.createElement('a');
            const minMins = document.getElementById('min-minutes') ? document.getElementById('min-minutes').value : 400;
            link.href = `report.html?id=${row['Wyscout id']}&team=${encodeURIComponent(row['Team'])}`;
            link.target = '_blank';
            link.textContent = 'View Card';
            link.className = 'generate-btn';
            link.style.padding = '6px 12px';
            link.style.fontSize = '0.8rem';
            link.style.marginTop = '0';
            link.style.display = 'inline-block';
            actionTd.appendChild(link);
            tr.appendChild(actionTd);

            body.appendChild(tr);
        });
    }

    // 3. Table Search Logic
    const searchInput = document.getElementById('table-search');
    if (searchInput) {
        searchInput.addEventListener('input', (e) => {
            const term = e.target.value.toLowerCase();
            const rows = document.querySelectorAll('#table-body tr');
            rows.forEach(tr => {
                const nameTd = tr.querySelector('td:first-child');
                if (nameTd) {
                    if (nameTd.textContent.toLowerCase().includes(term)) {
                        tr.style.display = '';
                    } else {
                        tr.style.display = 'none';
                    }
                }
            });
        });
    }

    // 4. Export CSV Logic
    const exportBtn = document.getElementById('export-csv-btn');
    if (exportBtn) {
        exportBtn.addEventListener('click', () => {
            if (!globalData || globalData.length === 0) {
                alert('No data to export.');
                return;
            }
            
            const cols = ['Player', 'Team', 'Competition', 'Age', 'Minutes played'].concat(currentMetrics);
            let csvContent = "data:text/csv;charset=utf-8," + cols.join(",") + "\n";
            
            globalData.forEach(row => {
                const rowData = cols.map(c => {
                    let val = row[c];
                    if (val === null || val === undefined) return '-';
                    if (typeof val === 'string') return `"${val.replace(/"/g, '""')}"`;
                    if (currentMetrics.includes(c) && currentCalcMode === 'Percentile') return Math.round(val);
                    if (typeof val === 'number') return val.toFixed(2);
                    return val;
                });
                csvContent += rowData.join(",") + "\n";
            });
            
            const encodedUri = encodeURI(csvContent);
            const link = document.createElement("a");
            link.setAttribute("href", encodedUri);
            link.setAttribute("download", "scouting_export.csv");
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        });
    }
});

function restoreState(state) {
    try {
        if (state.calc_mode) document.getElementById('calc-mode').value = state.calc_mode;
        if (state.baseline_mode) document.getElementById('baseline-mode').value = state.baseline_mode;
        if (state.min_minutes !== undefined) document.getElementById('min-minutes').value = state.min_minutes;
        if (state.max_minutes !== undefined) document.getElementById('max-minutes').value = state.max_minutes || "";
        if (state.min_age !== undefined) document.getElementById('min-age').value = state.min_age;
        if (state.max_age !== undefined) document.getElementById('max-age').value = state.max_age;
        if (state.foot && document.getElementById('foot')) document.getElementById('foot').value = state.foot;
        if (state.contract_expires_before && document.getElementById('contract-expires')) document.getElementById('contract-expires').value = state.contract_expires_before;
        if (state.position_groups && window.positionChoices) {
            window.positionChoices.setChoiceByValue(state.position_groups);
        }
        
        document.getElementById('active-metrics').innerHTML = '';
        if (state.metrics) {
            state.metrics.forEach(m => {
                addMetricRow(m);
            });
            setTimeout(() => {
                if (state.metric_filters) {
                    const activeRows = document.querySelectorAll('#active-metrics > div');
                    state.metric_filters.forEach(f => {
                        activeRows.forEach(row => {
                            if (row.querySelector('.metric-name-val').dataset.metric === f.metric) {
                                row.querySelector('.metric-type-val').value = f.type;
                                row.querySelector('.metric-min-val').value = f.min;
                            }
                        });
                    });
                }
            }, 50);
        }
        
        if (state.competition_tags && window.smartChoices) {
            window.smartChoices.setChoiceByValue(state.competition_tags);
        } else if (state.competitions && window.smartChoices) {
            window.smartChoices.setChoiceByValue(state.competitions.map(c => `League:${c}`));
        }
        if (state.continents && window.continentChoices) {
            window.continentChoices.setChoiceByValue(state.continents);
        }
        if (state.nationalities && window.nationalityChoices) {
            window.nationalityChoices.setChoiceByValue(state.nationalities);
        }
        
        setTimeout(() => {
            document.getElementById('btn-search').click();
        }, 100);
    } catch (e) {
        console.error("Failed to restore state", e);
    }
}
