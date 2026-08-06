const API_BASE = '/api/som';

// state
let models = [];
let searchTimeout = null;
let loadedModelsCache = {};
let preloadProgressInterval = null;
let kbdFocusIndex = -1; // keyboard navigation index for search dropdown
function updateChoice(elementId, instanceName, htmlContent, searchEnabled=false) {
    if(window[instanceName]) { window[instanceName].destroy(); }
    const el = document.getElementById(elementId);
    el.innerHTML = htmlContent;
    window[instanceName] = new Choices(el, { searchEnabled: searchEnabled, shouldSort: false, itemSelectText: '' });
}

let selectedForExport = new Set(); // batch export selection


// dom elements
const elModelSelect = document.getElementById('model-select');
const elPlayerSearch = document.getElementById('player-search');
const elSearchDropdown = document.getElementById('search-dropdown');
const elResultsList = document.getElementById('results-list');
const elLoadingSpinner = document.getElementById('loading-spinner');
const elPlaceholder = document.getElementById('placeholder');
const elTargetPlayerInfo = document.getElementById('target-player-info');
const elResultsHeader = document.getElementById('results-title-container');
const elResultsCount = document.getElementById('results-count');
const elExportPdfBtn = document.getElementById('export-pdf-btn');
const elExportSelectedBtn = document.getElementById('export-selected-btn');
const elTopLeaguesToggle = document.getElementById('top-leagues-toggle');
const elSelectedCount = document.getElementById('selected-count');

// model loading overlay
const elModelOverlay = document.getElementById('model-loading-overlay');
const elModelLoadingTitle = document.getElementById('model-loading-title');
const elModelLoadingSub = document.getElementById('model-loading-subtitle');
const elModelLoadingBar = document.getElementById('model-loading-bar');
const elModelLoadingStatus = document.getElementById('model-loading-status');

// filters
const elHybridToggle = document.getElementById('hybrid-toggle');
const elCoeffToggle = document.getElementById('coeff-toggle');
const elClusterWeightsToggle = document.getElementById('cluster-weights-toggle');
const elAgeMin = document.getElementById('age-min');
const elAgeMax = document.getElementById('age-max');
const elSeasonFilter = document.getElementById('season-filter');
const elTargetSeasonSelect = document.getElementById('target-season-select');
const elTargetTeamSelect = document.getElementById('target-team-select');
const elTopNInput = document.getElementById('top-n-input');
const elPositionFilter = document.getElementById('position-filter');
const elCompetitionTrigger = document.getElementById('competition-trigger');
const elCompetitionOptions = document.getElementById('competition-options');
const elMinMinutes = document.getElementById('min-minutes');
const elContractFilter = document.getElementById('contract-filter');
const elContractFilterGroup = document.getElementById('contract-filter-group');
const elApplyFiltersBtn = document.getElementById('apply-filters-btn');

// theme
const elThemeToggle = document.getElementById('theme-toggle');
const elThemeIconMoon = document.getElementById('theme-icon-moon');
const elThemeIconSun = document.getElementById('theme-icon-sun');

// view toggle
const elViewToggle = document.getElementById('view-toggle');
let currentView = localStorage.getItem('som-view-mode') || 'rows';

// cluster modal
const elClusterModal = document.getElementById('cluster-modal');
const elClusterModalTitle = document.getElementById('cluster-modal-title');
const elClusterModalBody = document.getElementById('cluster-modal-body');

// explain modal
const elExplainModal = document.getElementById('explain-modal');
const elExplainModalTitle = document.getElementById('explain-modal-title');
const elExplainModalBody = document.getElementById('explain-modal-body');
const elExplainModalClose = document.getElementById('explain-modal-close');
const elClusterModalClose = document.getElementById('cluster-modal-close');

// infinite scroll
const elScrollSentinel = document.getElementById('scroll-sentinel');
let allResults = []; // full results cache for infinite scroll
let renderedCount = 0;
const BATCH_SIZE = 15;

// ────────────────────────────── AUTH & INIT ──────────────────────────────


async function authenticatedFetch(url, options = {}) {
    return await fetch(url, options);
}

async function init() {
    // Global listener for coord links
    document.body.addEventListener('click', (e) => {
        if (e.target.classList.contains('coord-link')) {
            e.preventDefault();
            const x = parseInt(e.target.dataset.x);
            const y = parseInt(e.target.dataset.y);
            applyViewMode('map');
            setTimeout(() => {
                if (typeof openNodeExplorer === 'function') openNodeExplorer(x, y);
            }, 500); // give map time to render if needed
        }
    });

    if (typeof elApp !== 'undefined' && elApp) {
        elApp.style.display = 'flex';
    }
    await initDashboard();
}

// Toggle contract filter visibility for current-season models
function toggleContractFilter(modelKey) {
    const isCurrent = modelKey && (modelKey.includes('current') || modelKey.includes('25-26') || modelKey.includes('hdbscan') || modelKey.includes('test'));
    if (elContractFilterGroup) {
        elContractFilterGroup.style.display = isCurrent ? '' : 'none';
    }
}

async function initDashboard() {
    await fetchModels();

    // Preload the default model immediately
    if (elModelSelect.value) {
        await preloadModel(elModelSelect.value);
    }

    // Theme restoration
    if (localStorage.getItem('theme') === 'light') {
        document.documentElement.classList.add('theme-light');
        elThemeIconMoon.classList.add('hidden');
        elThemeIconSun.classList.remove('hidden');
    }

    // Check for pre-selected player in URL
    const urlParams = new URLSearchParams(window.location.search);
    const idParam = urlParams.get('id');
    const playerParam = urlParams.get('player');
    const teamParam = urlParams.get('team');
    const seasonParam = urlParams.get('season');
    if (idParam && playerParam) {
        // Wait briefly for map to render
        setTimeout(() => {
            window.currentTarget = {
                name: playerParam,
                wyscout_id: parseInt(idParam)
            };
            if (seasonParam) window.currentSeason = seasonParam;
            if (teamParam) window.currentTeam = teamParam;
            
            fetchSimilar(playerParam, parseInt(idParam), seasonParam, teamParam);
            elPlayerSearch.value = playerParam;
        }, 500);
    }

    // Wire events
    elPlayerSearch.addEventListener('input', handleSearchInput);
    elPlayerSearch.addEventListener('keydown', handleSearchKeyboard);

    // Theme toggle (if it exists in the DOM)
    if (elThemeToggle) {
        elThemeToggle.addEventListener('click', () => {
            document.documentElement.classList.toggle('theme-light');
            const isLight = document.documentElement.classList.contains('theme-light');
            localStorage.setItem('theme', isLight ? 'light' : 'dark');
            if (elThemeIconMoon) elThemeIconMoon.classList.toggle('hidden', isLight);
            if (elThemeIconSun) elThemeIconSun.classList.toggle('hidden', !isLight);
        });
    }

    // Retrigger filters automatically ONLY for toggle switches
    const retriggerFilters = [elHybridToggle, elCoeffToggle, elClusterWeightsToggle, document.getElementById('archetype-toggle'), elTopLeaguesToggle].filter(Boolean);
    retriggerFilters.forEach(f => f.addEventListener('change', async (e) => {
        if (window.currentTarget) {
            fetchSimilar(window.currentTarget.name, window.currentTarget.wyscout_id, window.currentSeason);
        }
    }));

    // Remove automatic fetch from position filter - let Apply Filters handle it
    // (Old code had it implicit or wired elsewhere, ensuring it's not here)

    // Manual apply filters button
    if (elApplyFiltersBtn) {
        elApplyFiltersBtn.addEventListener('click', () => {
            if (window.currentTarget) {
                fetchSimilar(window.currentTarget.name, window.currentTarget.wyscout_id, window.currentSeason);
            }
        });
    }

    // Model selector special handler
    elModelSelect.addEventListener('change', async () => {
        window.currentSeason = null;
        window.currentTeam = null;
        currentSomMapData = null; // Reset map data on model change
        elTargetSeasonSelect.innerHTML = '<option value="">Search a player first...</option>';
        elTargetSeasonSelect.disabled = true;
        elTargetTeamSelect.innerHTML = '<option value="">Select season first...</option>';
        elTargetTeamSelect.disabled = true;
        toggleContractFilter(elModelSelect.value);
        await preloadModel(elModelSelect.value);
        await loadMetadata(elModelSelect.value);
        
        // Re-render map if we are in map view
        const activeViewBtn = document.querySelector('.view-btn.active');
        if (activeViewBtn && activeViewBtn.dataset.mode === 'map') {
            if (typeof renderSomMap === 'function') renderSomMap();
        }
        
        if (window.currentTarget) {
            fetchSimilar(window.currentTarget.name, window.currentTarget.wyscout_id);
        }
    });    // Target season change
    elTargetSeasonSelect.addEventListener('change', () => {
        window.currentSeason = elTargetSeasonSelect.value || null;
        // Reset team picker when season changes
        window.currentTeam = null;
        elTargetTeamSelect.innerHTML = '<option value="">All Teams</option>';
        elTargetTeamSelect.disabled = true;
        if (window.currentTarget) {
            fetchSimilar(window.currentTarget.name, window.currentTarget.wyscout_id, window.currentSeason);
        }
    });

    // Target team change
    elTargetTeamSelect.addEventListener('change', () => {
        window.currentTeam = elTargetTeamSelect.value || null;
        if (window.currentTarget) {
            fetchSimilar(window.currentTarget.name, window.currentTarget.wyscout_id, window.currentSeason);
        }
    });

    // Close dropdown on outside click
    document.addEventListener('click', (e) => {
        if (!elPlayerSearch.contains(e.target) && !elSearchDropdown.contains(e.target)) {
            elSearchDropdown.classList.add('hidden');
        }
    });

    // Export PDF (all results)
    elExportPdfBtn.addEventListener('click', async () => {
        if (!window.currentTarget || !elModelSelect.value || !window.lastSearchData) return;
        await exportPdf(window.lastSearchData.results || []);
    });

    // Export Selected (batch)
    elExportSelectedBtn.addEventListener('click', async () => {
        if (selectedForExport.size === 0 || !window.lastSearchData) return;
        const selectedResults = (window.lastSearchData.results || []).filter((_, i) => selectedForExport.has(i));
        await exportPdf(selectedResults);
    });

    // Cluster modal close
    elClusterModalClose.addEventListener('click', () => elClusterModal.classList.add('hidden'));
    elClusterModal.addEventListener('click', (e) => {
        if (e.target === elClusterModal) elClusterModal.classList.add('hidden');
    });

    // Infinite scroll observer
    const scrollObserver = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting && renderedCount < allResults.length) {
            renderNextBatch();
        }
    }, { threshold: 0.1 });
    scrollObserver.observe(elScrollSentinel);

    // Load metadata for initial model
    if (elModelSelect.value) {
        await loadMetadata(elModelSelect.value);
    }
}

// ────────────────────────────── EXPORT PDF ──────────────────────────────
async function exportPdf(results) {
    const payload = {
        model: elModelSelect.value,
        hybrid: elHybridToggle.checked,
        adj_magnitude: elCoeffToggle ? elCoeffToggle.checked : false,
        target_name: window.lastSearchData.target || window.currentTarget.name,
        target_details: window.lastSearchData.target_details || {},
        results: results
    };

    elExportPdfBtn.textContent = 'Exporting…';
    elExportPdfBtn.disabled = true;

    try {
        const res = await fetch(`${API_BASE}/export-pdf`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            throw new Error(errData.detail || 'Export failed');
        }

        // Extract filename from Content-Disposition header or build one
        let filename = `scouting_report_${payload.target_name.replace(/\s+/g, '_')}.pdf`;
        const cd = res.headers.get('content-disposition');
        if (cd) {
            const match = cd.match(/filename="?([^";\n]+)"?/);
            if (match) filename = match[1];
        }

        const blob = await res.blob();

        // Use msSaveBlob for Edge/IE compatibility, otherwise use anchor
        if (window.navigator && window.navigator.msSaveOrOpenBlob) {
            window.navigator.msSaveOrOpenBlob(blob, filename);
        } else {
            const blobUrl = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.style.display = 'none';
            link.href = blobUrl;
            link.setAttribute('download', filename);
            document.body.appendChild(link);
            link.click();
            // Give the browser enough time to start the download
            setTimeout(() => {
                URL.revokeObjectURL(blobUrl);
                link.remove();
            }, 1000);
        }
    } catch (e) {
        console.error('PDF export failed:', e);
        alert('Failed to export PDF: ' + e.message);
    } finally {
        elExportPdfBtn.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3" /></svg> Export PDF`;
        elExportPdfBtn.disabled = false;
    }
}

// ────────────────────────────── METADATA ──────────────────────────────
async function loadMetadata(modelKey) {
    try {
        const res = await fetch(`${API_BASE}/metadata?model=${modelKey}`);
        const data = await res.json();

        // Populate position groups
        elPositionFilter.innerHTML = '<option value="">All Positions</option>';
        (data.position_groups || []).forEach(pg => {
            if (pg && pg !== 'Unknown') {
                const opt = document.createElement('option');
                opt.value = pg;
                opt.textContent = pg;
                elPositionFilter.appendChild(opt);
            }
        });

        // Initialize smart competition filter if not already done
        if (!window.smartChoices) {
            try {
                // Force bypass any cached HTML styles that break Choices.js layout
                const sc = document.getElementById('smart-competitions');
                if (sc) {
                    sc.style.height = 'auto';
                    sc.style.minHeight = '44px';
                }
                
                window.smartChoices = await initSmartCompetitionFilter('smart-competitions');
                if (!window.smartChoices) {
                    document.getElementById('smart-competitions').innerHTML = '<option>Failed to init: API or DOM error</option>';
                }
            } catch (err) {
                document.getElementById('smart-competitions').innerHTML = '<option>Error: ' + err.message + '</option>';
                console.error("SmartChoices init error:", err);
            }
        }
    } catch (e) {
        console.error('Failed to load metadata:', e);
    }
}


// ────────────────────────────── MODELS ──────────────────────────────
async function fetchModels() {
    try {
        const res = await fetch(`${API_BASE}/models`);
        const data = await res.json();
        models = data.models;

        elModelSelect.innerHTML = '';
        models.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.key;
            opt.textContent = `${m.name} (${m.size_mb}MB)`;
            if (!m.available) {
                opt.disabled = true;
                opt.textContent += ' - Not Found';
            }
            elModelSelect.appendChild(opt);
        });

        const sr = models.find(m => m.key === 'senior_current' && m.available);
        if (sr) elModelSelect.value = sr.key;
        else if (models.find(m => m.available)) elModelSelect.value = models.find(m => m.available).key;

        // Ensure visibility is correct after populating
        toggleContractFilter(elModelSelect.value);

    } catch (e) {
        console.error('Failed to fetch models:', e);
        elModelSelect.innerHTML = '<option disabled>Error loading models</option>';
    }
}

// ────────────────────────────── SEARCH ──────────────────────────────
function handleSearchInput(e) {
    const query = e.target.value.trim();
    kbdFocusIndex = -1;

    if (searchTimeout) clearTimeout(searchTimeout);

    if (query.length < 2) {
        elSearchDropdown.innerHTML = '';
        elSearchDropdown.classList.add('hidden');
        return;
    }

    searchTimeout = setTimeout(async () => {
        const model = elModelSelect.value;
        if (!model) return;

        try {
            const res = await fetch(`${API_BASE}/search?model=${model}&query=${encodeURIComponent(query)}`);
            const data = await res.json();
            renderSearchDropdown(data.results);
        } catch (err) {
            console.error(err);
        }
    }, 500);
}

function handleSearchKeyboard(e) {
    const items = elSearchDropdown.querySelectorAll('.search-result-item');
    if (!items.length || elSearchDropdown.classList.contains('hidden')) return;

    if (e.key === 'ArrowDown') {
        e.preventDefault();
        kbdFocusIndex = Math.min(kbdFocusIndex + 1, items.length - 1);
        updateKbdFocus(items);
    } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        kbdFocusIndex = Math.max(kbdFocusIndex - 1, 0);
        updateKbdFocus(items);
    } else if (e.key === 'Enter') {
        e.preventDefault();
        if (kbdFocusIndex >= 0 && kbdFocusIndex < items.length) {
            items[kbdFocusIndex].click();
        }
    } else if (e.key === 'Escape') {
        elSearchDropdown.classList.add('hidden');
        kbdFocusIndex = -1;
    }
}

function updateKbdFocus(items) {
    items.forEach((it, i) => {
        it.classList.toggle('kbd-active', i === kbdFocusIndex);
        if (i === kbdFocusIndex) it.scrollIntoView({ block: 'nearest' });
    });
}

function renderSearchDropdown(results) {
    elSearchDropdown.innerHTML = '';
    kbdFocusIndex = -1;

    if (!results || results.length === 0) {
        elSearchDropdown.innerHTML = '<div class="search-result-item"><span class="result-name" style="color:var(--text-muted)">No players found</span></div>';
        elSearchDropdown.classList.remove('hidden');
        return;
    }

    results.forEach(p => {
        const item = document.createElement('div');
        item.className = 'search-result-item';

        const team = p.team_within_selected_timeframe || p.team_within_selected_timeframe || p.team_timeframe || p.team || 'Unknown';
        const pos = p.primary_position || '?';
        const season = p.season || '';

        item.innerHTML = `
            <div>
                <div class="result-name">${p.name}</div>
                <div class="result-meta">
                    <span>${team}</span>
                    ${season ? `<span>| ${season}</span>` : ''}
                    <span>| Age: ${p.age || '?'}</span>
                </div>
            </div>
            <div class="result-position">${pos}</div>
        `;

        item.addEventListener('click', () => {
            elPlayerSearch.value = p.name;
            elSearchDropdown.classList.add('hidden');
            elSearchDropdown.innerHTML = '';

            window.currentTarget = p;
            window.currentSeason = p.season || null;

            if (window.currentSeason) {
                elTargetSeasonSelect.value = window.currentSeason;
            }

            fetchSimilar(p.name, p.wyscout_id, window.currentSeason);
        });

        elSearchDropdown.appendChild(item);
    });

    elSearchDropdown.classList.remove('hidden');
}

// ────────────────────────────── SIMILAR SEARCH ──────────────────────────────
async function fetchSimilar(playerName, wyscoutId, targetSeason = null, passedTargetTeam = null) {
    const model = elModelSelect.value;
    if (!model) return;

    // UI states
    elPlaceholder.classList.add('hidden');
    elTargetPlayerInfo.classList.add('hidden');
    elResultsHeader.classList.add('hidden');
    elExportPdfBtn.classList.add('hidden');
    elExportSelectedBtn.classList.add('hidden');
    elResultsList.innerHTML = '';
    elScrollSentinel.classList.add('hidden');
    elLoadingSpinner.classList.remove('hidden');
    selectedForExport.clear();
    updateSelectedCount();

    // Collect all filter params
    const hybrid = elHybridToggle.checked;
    const adjMagnitude = elCoeffToggle ? elCoeffToggle.checked : false;
    const useClusterWeights = elClusterWeightsToggle ? elClusterWeightsToggle.checked : false;
    const elArchetypeToggle = document.getElementById('archetype-toggle');
    const useArchetype = elArchetypeToggle ? elArchetypeToggle.checked : false;
    const minAge = elAgeMin.value;
    const maxAge = elAgeMax.value;
    const seasons = elSeasonFilter.value;
    const topN = elTopNInput.value || 50; // fetch more for infinite scroll
    const posGroup = elPositionFilter.value;
    const selectedTags = window.smartChoices ? window.smartChoices.getValue(true) : [];
    const selectedComps = resolveSmartCompetitions(selectedTags);
    let competition = selectedComps.length > 0 ? selectedComps.join(',') : '';
    
    const topLeaguesOnly = elTopLeaguesToggle ? elTopLeaguesToggle.checked : false;
    if (topLeaguesOnly) {
        competition = "__TOP_LEAGUES__";
    }
    const minMinutes = elMinMinutes.value;
    const footFilter = document.getElementById('foot-filter') ? document.getElementById('foot-filter').value : '';
    const minHeight = document.getElementById('height-min') ? document.getElementById('height-min').value : '';
    const maxHeight = document.getElementById('height-max') ? document.getElementById('height-max').value : '';

    let url = `${API_BASE}/similar?model=${model}&player=${encodeURIComponent(playerName)}&top=${topN}&hybrid=${hybrid}&adj_magnitude=${adjMagnitude}&use_cluster_weights=${useClusterWeights}&use_archetype=${useArchetype}`;
    if (wyscoutId) url += `&wyscout_id=${wyscoutId}`;
    if (targetSeason) url += `&season=${encodeURIComponent(targetSeason)}`;
    
    // Use passedTargetTeam if provided (e.g. from URL), otherwise read from select
    const targetTeam = passedTargetTeam || (elTargetTeamSelect ? elTargetTeamSelect.value : '');
    if (targetTeam) url += `&target_team=${encodeURIComponent(targetTeam)}`;

    if (minAge) url += `&min_age=${minAge}`;
    if (maxAge) url += `&max_age=${maxAge}`;
    if (seasons) url += `&result_season=${encodeURIComponent(seasons)}`;
    if (posGroup) url += `&position_group=${encodeURIComponent(posGroup)}`;
    if (competition) url += `&competition=${encodeURIComponent(competition)}`;
    if (minMinutes) url += `&min_minutes=${minMinutes}`;
    if (footFilter) url += `&foot=${encodeURIComponent(footFilter)}`;
    if (minHeight) url += `&min_height=${minHeight}`;
    if (maxHeight) url += `&max_height=${maxHeight}`;
    const contractVal = elContractFilter ? elContractFilter.value : '';
    if (contractVal) url += `&max_contract=${encodeURIComponent(contractVal)}`;
    
    // Add cache buster to bypass proxy cache when toggles are repeatedly clicked
    url += `&_t=${Date.now()}`;

    try {
        const res = await fetch(url);
        const data = await res.json();

        // Cache results
        window.lastSearchData = data;

        elLoadingSpinner.classList.add('hidden');

        if (!data.results || data.results.length === 0) {
            elResultsHeader.classList.remove('hidden');
            elExportPdfBtn.classList.add('hidden');
            elResultsCount.textContent = 'No matching players found.';
        } else {
            renderTargetPlayer(data.target_details, playerName);

            // Infinite scroll: cache all results, render first batch
            allResults = data.results;
            renderedCount = 0;
            elResultsList.innerHTML = '';
            window._isHybrid = hybrid;
            window._targetDetails = data.target_details;
            renderNextBatch();

            elExportPdfBtn.classList.remove('hidden');
            elScrollSentinel.classList.toggle('hidden', allResults.length <= BATCH_SIZE);
        }

        if (elApplyFiltersBtn) elApplyFiltersBtn.disabled = false;

        // Handle target seasons dropdown
        if (data.available_seasons && data.available_seasons.length > 0) {
            elTargetSeasonSelect.disabled = false;

            // Always rebuild the options list so all seasons are visible
            elTargetSeasonSelect.innerHTML = '<option value="">Most Recent Available</option>';
            data.available_seasons.forEach(s => {
                const opt = document.createElement('option');
                opt.value = s;
                opt.textContent = s;
                elTargetSeasonSelect.appendChild(opt);
            });

            if (window.currentSeason && data.available_seasons.includes(window.currentSeason)) {
                elTargetSeasonSelect.value = window.currentSeason;
            } else {
                elTargetSeasonSelect.value = '';
                window.currentSeason = null;
            }
        } else {
            elTargetSeasonSelect.innerHTML = '<option value="">N/A</option>';
            elTargetSeasonSelect.disabled = true;
        }

        // Handle target teams dropdown
        if (data.available_teams && data.available_teams.length > 1) {
            elTargetTeamSelect.disabled = false;
            elTargetTeamSelect.innerHTML = '<option value="">All Teams</option>';
            data.available_teams.forEach(t => {
                const opt = document.createElement('option');
                opt.value = t;
                opt.textContent = t;
                elTargetTeamSelect.appendChild(opt);
            });
            if (window.currentTeam && data.available_teams.includes(window.currentTeam)) {
                elTargetTeamSelect.value = window.currentTeam;
            } else {
                elTargetTeamSelect.value = '';
                window.currentTeam = null;
            }
        } else {
            elTargetTeamSelect.innerHTML = '<option value="">N/A</option>';
            elTargetTeamSelect.disabled = true;
            window.currentTeam = null;
        }

    } catch (e) {
        console.error(e);
        elLoadingSpinner.classList.add('hidden');
        elResultsHeader.classList.remove('hidden');
        elResultsCount.textContent = 'An error occurred during search.';
    } finally {
        if (elApplyFiltersBtn && window.currentTarget) {
            elApplyFiltersBtn.disabled = false;
        }
    }
}

// ────────────────────────────── TEAM AVATAR ──────────────────────────────
function teamAvatar(teamName, comp, isLarge = false) {
    if (!teamName || teamName === 'Unknown') return '<div class="team-avatar" style="background: var(--bg-dark);">?</div>';
    
    // Hash team name to a consistent HSL hue for fallback
    let hash = 0;
    for (let i = 0; i < teamName.length; i++) {
        hash = teamName.charCodeAt(i) + ((hash << 5) - hash);
    }
    const hue = Math.abs(hash) % 360;
    const initials = teamName.split(/[\s-]+/).map(w => w.charAt(0).toUpperCase()).slice(0, 2).join('');
    
    const sizeStr = isLarge ? 'width: 80px; height: 80px; font-size: 2rem;' : '';
    const imgSizeStr = isLarge ? 'width: 80px; height: 80px;' : '';
    
    const fallbackStr = `<div class="team-avatar" style="background: transparent; color: var(--text-primary); ${sizeStr}">${initials}</div>`;
    const escapedFallback = fallbackStr.replace(/"/g, '&quot;');
    const escapedAlt = (teamName || '').replace(/"/g, '&quot;');
    
    let logoUrl = `/api/data/logo/${encodeURIComponent(teamName)}`;
    if (comp && comp !== '?') {
        logoUrl += `?comp=${encodeURIComponent(comp)}`;
    }
    
    return `<img src="${logoUrl}" class="team-avatar" style="background: transparent; object-fit: contain; clip-path: inset(2px); ${imgSizeStr}" data-fallback="${escapedFallback}" onerror="this.onerror=null; this.outerHTML=this.dataset.fallback;" alt="${escapedAlt}">`;
}

// ────────────────────────────── RENDER TARGET ──────────────────────────────
function renderTargetPlayer(details, fallbackName) {
    const name = details.player || details.player_name || details.name || fallbackName;
    const team = details.team_within_selected_timeframe || details.team_timeframe || details.team || 'Unknown Team';
    const season = details.season ? `(${details.season})` : '';
    const pos = details.primary_position || '?';
    const age = details.age || '?';

    const coordsHTML = (details.bmu_x !== undefined && details.bmu_y !== undefined) 
        ? `<span>•</span><span><a href="#" class="coord-link" data-x="${details.bmu_x}" data-y="${details.bmu_y}" style="color:var(--accent-primary);text-decoration:underline;">Coords: (${details.bmu_x}, ${details.bmu_y})</a></span>` 
        : '';

    elTargetPlayerInfo.innerHTML = `
        <div class="target-player-header">
            <div style="font-size: 0.8rem; color: var(--accent-tertiary); text-transform: uppercase; font-weight: 700; margin-bottom: 4px;">Target Profile</div>
            <h2>${name}</h2>
            <div class="target-meta">
                <span>${team} ${season}</span>
                <span>•</span>
                <span>Pos: ${pos}</span>
                <span>•</span>
                <span>Age: ${age}</span>
                ${details.contract_expires ? `<span>•</span><span>📋 ${details.contract_expires.substring(0, 7)}</span>` : ''}
                ${coordsHTML}
            </div>
        </div>
        ${teamAvatar(team, details.competition || details.league, true)}
    `;
    elTargetPlayerInfo.classList.remove('hidden');
}

// ────────────────────────────── RENDER RESULTS ──────────────────────────────
function renderNextBatch() {
    const isHybrid = window._isHybrid;
    const targetDetails = window._targetDetails || {};
    const batch = allResults.slice(renderedCount, renderedCount + BATCH_SIZE);

    if (batch.length === 0) {
        elScrollSentinel.classList.add('hidden');
        return;
    }

    elResultsHeader.classList.remove('hidden');
    elResultsCount.textContent = `Found ${allResults.length} highly similar profiles`;

    batch.forEach((r, batchIdx) => {
        const idx = renderedCount + batchIdx;
        const row = document.createElement('div');
        row.className = 'list-row';
        row.style.animationDelay = `${batchIdx * 0.05}s`;
        row.dataset.resultIndex = idx;

        const name = r.player || r.player_name || r.name || 'Unknown';
        const team = r.team_within_selected_timeframe || r.team_timeframe || r.team || 'Unknown';
        const season = r.season ? `(${r.season})` : '';
        const age = r.age ? `Age: ${r.age}` : '';
        const pos = r.primary_position || '-';
        const role = r.cluster_label || 'Unknown Role';
        const mins = r.minutes_played ? `${r.minutes_played}'` : '';

        let scoreLabel = 'Distance';
        let scoreVal = r.distance ? r.distance.toFixed(3) : '-';
        let colorClass = 'medium';

        if (isHybrid && r.hybrid_idx !== undefined && r.hybrid_idx !== null) {
            scoreLabel = 'Hybrid Idx';
            scoreVal = r.hybrid_idx.toFixed(1);
            colorClass = parseFloat(scoreVal) >= 100 ? 'high' : 'medium';
        } else if (r['similarity_%'] !== undefined && r['similarity_%'] !== null) {
            scoreVal = r['similarity_%'].toFixed(1) + '%';
            scoreLabel = 'Similarity';
            colorClass = parseFloat(r['similarity_%']) >= 90 ? 'high' : 'medium';
        }

        const simFillWidth = r['similarity_%'] ? `${Math.min(r['similarity_%'], 100)}%` : '0%';

        // Diff table
        let diffHtml = '';
        if (Object.keys(targetDetails).length > 0) {
            const excludedKeys = ['wyId', 'wyscout_id', 'original_index', 'bmu_x', 'bmu_y', 'cluster_id', 'player', 'name', 'player_name', 'team', 'season', 'team_timeframe', 'team_within_selected_timeframe', 'competition', 'division', 'position_group', 'primary_position', 'contract_expires', 'on_loan', 'team_logo', 'passport_country', 'birth_country', 'foot', 'position', 'secondary_position', 'third_position', 'birthday', 'primary_position_pct', 'secondary_position_pct', 'third_position_pct'];
            let rowsHtml = '';
            for (const key in targetDetails) {
                if (excludedKeys.includes(key) || typeof targetDetails[key] !== 'number') continue;
                if (r[key] === undefined || r[key] === null || typeof r[key] !== 'number') continue;

                const tVal = targetDetails[key].toFixed(2);
                const rVal = r[key].toFixed(2);

                const displayKey = key.replace(/_/g, ' ').toUpperCase();
                rowsHtml += `
                    <tr>
                        <td>${displayKey}</td>
                        <td>${tVal}</td>
                        <td>${rVal}</td>
                    </tr>
                `;
            }
            if (rowsHtml) {
                diffHtml = `
                    <div class="expanded-comparison" onclick="event.stopPropagation()">
                        <table class="comparison-table">
                            <thead>
                                <tr>
                                    <th>Metric</th>
                                    <th>Target Data</th>
                                    <th>Profile Data</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${rowsHtml}
                            </tbody>
                        </table>
                    </div>
                `;
            }
        }

        row.innerHTML = `
            <div class="row-compact">
                <label class="row-checkbox" onclick="event.stopPropagation()">
                    <input type="checkbox" data-idx="${idx}" ${selectedForExport.has(idx) ? 'checked' : ''}>
                    <span class="checkbox-custom"></span>
                </label>
                <div class="row-rank">#${idx + 1}</div>
                <div class="row-main">
                    <div class="row-name">
                        ${name}
                    </div>
                    <div class="row-meta">
                        ${team} ${season} &nbsp;|&nbsp; <strong style="color:var(--text-primary)">${pos}</strong> &nbsp;|&nbsp; ${age} ${mins ? `&nbsp;|&nbsp; ${mins}` : ''} ${r.contract_expires ? `&nbsp;|&nbsp; <span class="contract-tag" title="Contract expires">📋 ${r.contract_expires.substring(0, 7)}</span>` : ''} ${(r.bmu_x !== undefined && r.bmu_y !== undefined) ? `&nbsp;|&nbsp; <a href="#" class="coord-link" data-x="${r.bmu_x}" data-y="${r.bmu_y}" style="color:var(--accent-primary);text-decoration:underline;">Coords: (${r.bmu_x}, ${r.bmu_y})</a>` : ''}
                    </div>
                    <div class="sim-bar-bg" style="margin-top: 8px;">
                        <div class="sim-bar-fill" style="width: 0%"></div>
                    </div>
                </div>
                <div class="row-stats">
                    ${isHybrid && r.hybrid_idx !== undefined && r.hybrid_idx !== null ? `
                    <div class="row-stat">
                        <span class="metric-label">Magnitude</span>
                        <span class="metric-val">${r.magnitude ? r.magnitude.toFixed(2) : '-'}</span>
                    </div>
                    <div class="row-stat">
                        <span class="metric-label">Similarity</span>
                        <span class="metric-val">${r['similarity_%'] ? r['similarity_%'].toFixed(1) : '-'}%</span>
                    </div>
                    ` : ''}
                </div>
                <div class="row-score">
                    <div class="score-value ${colorClass}">${scoreVal}</div>
                    <div class="score-label">${scoreLabel}</div>
                </div>
                <div class="card-logo-compare">
                    <img src="logo.png" alt="Logo" class="card-logo">
                    <button class="explain-btn" data-candidate-idx="${r.original_index}" title="Compare stats vs target">Compare</button>
                </div>
            </div>
            ${diffHtml}
        `;

        // Row expand click
        row.addEventListener('click', () => row.classList.toggle('is-expanded'));

        // Batch selection checkbox
        const cb = row.querySelector('input[type="checkbox"]');
        cb.addEventListener('change', (e) => {
            const i = parseInt(e.target.dataset.idx);
            if (e.target.checked) selectedForExport.add(i);
            else selectedForExport.delete(i);
            updateSelectedCount();
        });

        // Explain button click → open explain modal
        const explainBtn = row.querySelector('.explain-btn');
        if (explainBtn) {
            explainBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                const candidateIdx = parseInt(explainBtn.dataset.candidateIdx);
                const candidateName = name;
                openExplainModal(candidateIdx, candidateName);
            });
        }

        // Cluster badge click → open explorer
        const badge = row.querySelector('.cluster-badge.clickable');
        if (badge) {
            badge.addEventListener('click', (e) => {
                e.stopPropagation();
                openClusterExplorer(badge.dataset.cluster);
            });
        }

        elResultsList.appendChild(row);

        // Animate sim bar
        setTimeout(() => {
            const bar = row.querySelector('.sim-bar-fill');
            if (bar) bar.style.width = simFillWidth;
        }, 50);
    });

    renderedCount += batch.length;
    elScrollSentinel.classList.toggle('hidden', renderedCount >= allResults.length);
}

function updateSelectedCount() {
    elSelectedCount.textContent = selectedForExport.size;
    elExportSelectedBtn.classList.toggle('hidden', selectedForExport.size === 0);
}

// ────────────────────────────── CLUSTER EXPLORER ──────────────────────────────
async function openClusterExplorer(clusterLabel) {
    elClusterModalTitle.textContent = `Cluster: ${clusterLabel}`;
    elClusterModalBody.innerHTML = '<div class="spinner-container"><div class="spinner"></div><p>Loading cluster members…</p></div>';
    elClusterModal.classList.remove('hidden');

    try {
        const model = elModelSelect.value;
        const res = await fetch(`${API_BASE}/cluster-players?model=${model}&cluster_label=${encodeURIComponent(clusterLabel)}`);
        const data = await res.json();

        if (!data.players || data.players.length === 0) {
            elClusterModalBody.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">No players found in this cluster.</p>';
            return;
        }

        let html = `<p class="cluster-count">${data.players.length} players in this cluster</p><div class="cluster-list">`;
        data.players.forEach(p => {
            html += `
                <div class="cluster-player-row">
                    ${teamAvatar(p.team_within_selected_timeframe || p.team_timeframe || p.team || 'Unknown', p.competition)}
                    <div class="cluster-player-info">
                        <div class="cluster-player-name">${p.name || p.player || 'Unknown'}</div>
                        <div class="cluster-player-meta">${p.team_within_selected_timeframe || p.team_timeframe || p.team || '?'} &bull; ${p.competition || '?'} &bull; ${p.season || '?'} &bull; ${p.primary_position || '?'} &bull; Age: ${p.age || '?'}
                        </div>
                    </div>
                </div>
            `;
        });
        html += '</div>';
        elClusterModalBody.innerHTML = html;

    } catch (e) {
        console.error('Cluster explorer error:', e);
        elClusterModalBody.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">Failed to load cluster data.</p>';
    }
}

// ────────────────────────────── PRELOAD MODEL ──────────────────────────────
async function preloadModel(modelKey) {
    if (!modelKey) return;
    if (loadedModelsCache[modelKey]) return;

    const modelInfo = models.find(m => m.key === modelKey);
    const modelName = modelInfo ? modelInfo.name : modelKey;
    const sizeMb = modelInfo ? modelInfo.size_mb : 0;

    elModelLoadingTitle.textContent = `Loading: ${modelName}`;
    elModelLoadingSub.textContent = sizeMb > 100
        ? `Deserializing ${sizeMb.toFixed(0)} MB of SOM weights and building search index…`
        : `Loading model data and building search index…`;
    elModelLoadingBar.style.width = '0%';
    elModelLoadingStatus.textContent = 'Initializing…';
    elModelOverlay.classList.remove('hidden');

    const estimatedSeconds = Math.max(2, sizeMb / 10);
    let progress = 0;
    const startTime = Date.now();

    preloadProgressInterval = setInterval(() => {
        const elapsed = (Date.now() - startTime) / 1000;
        progress = Math.min(90, (elapsed / estimatedSeconds) * 70 + Math.log(elapsed + 1) * 8);
        elModelLoadingBar.style.width = `${progress}%`;

        if (progress < 30) elModelLoadingStatus.textContent = 'Deserializing model weights…';
        else if (progress < 60) elModelLoadingStatus.textContent = 'Extracting cluster grid…';
        else elModelLoadingStatus.textContent = 'Building search index…';
    }, 200);

    try {
        const res = await fetch(`${API_BASE}/preload?model=${modelKey}`);
        const data = await res.json();
        clearInterval(preloadProgressInterval);
        elModelLoadingBar.style.width = '100%';
        elModelLoadingStatus.textContent = data.load_time_s ? `Loaded in ${data.load_time_s}s ✓` : 'Ready ✓';
        loadedModelsCache[modelKey] = true;
        await new Promise(r => setTimeout(r, 600));
    } catch (e) {
        clearInterval(preloadProgressInterval);
        elModelLoadingStatus.textContent = 'Error loading model';
        console.error('Model preload failed:', e);
        await new Promise(r => setTimeout(r, 1500));
    }

    elModelOverlay.classList.add('hidden');
}

// ────────────────────────────── EXPLAIN DIFFERENCE ──────────────────────────────
async function openExplainModal(candidateIdx, candidateName) {
    const targetDetails = window._targetDetails || {};
    const targetIdx = targetDetails.original_index;
    if (targetIdx === undefined || targetIdx === null || isNaN(candidateIdx)) {
        console.warn('Missing indices for explain', targetIdx, candidateIdx);
        return;
    }

    const targetName = targetDetails.player || targetDetails.player_name || 'Target';
    elExplainModalTitle.textContent = `${targetName} vs ${candidateName}`;
    elExplainModalBody.innerHTML = '<div class="spinner-container"><div class="spinner"></div><p>Analyzing feature differences...</p></div>';
    elExplainModal.classList.remove('hidden');

    try {
        const model = elModelSelect.value;
        const res = await fetch(`${API_BASE}/explain?model=${model}&target_idx=${targetIdx}&candidate_idx=${candidateIdx}`);
        const data = await res.json();

        if (!data.features || data.features.length === 0) {
            elExplainModalBody.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">No feature data available.</p>';
            return;
        }

        let pros = [];
        let cons = [];
        let all_features = [];

        data.features.forEach(f => {
            const displayFeat = f.feature.replace(/_/g, ' ').replace(/per 90/g, '/90').replace(/ pct/g, '%').toUpperCase();
            
            // rawT/rawC are raw metrics (like 0.3 goals)
            const rawT = (f.raw_target !== null && f.raw_target !== undefined) ? Number(f.raw_target) : f.scaled_target;
            const rawC = (f.raw_candidate !== null && f.raw_candidate !== undefined) ? Number(f.raw_candidate) : f.scaled_candidate;
            
            // f.diff comes from backend (scaled_candidate - scaled_target). This is the true SOM metric difference!
            const zDiff = f.diff; 
            const contrib = f.contribution_pct || 0; // The % this feature contributes to total distance (dissimilarity)

            // We calculate raw diff just for table view
            const rawDiff = rawC - rawT;

            const item = { 
                ...f, 
                displayFeat, 
                rawT: !isNaN(rawT) ? rawT.toFixed(2).replace(/\.00$/,'') : '-', 
                rawC: !isNaN(rawC) ? rawC.toFixed(2).replace(/\.00$/,'') : '-', 
                zDiff: zDiff,
                contrib: contrib,
                rawDiff: rawDiff
            };
            
            // We split Pros and Cons based on Z-Score diff (does he offer MORE or LESS of the attribute?)
            if (zDiff > 0.1) {
                pros.push(item);
            } else if (zDiff < -0.1) {
                cons.push(item);
            }
            all_features.push(item);
        });

        // Sort by how much they push the players apart (contribution to distance)
        pros.sort((a, b) => b.contrib - a.contrib);
        cons.sort((a, b) => b.contrib - a.contrib);
        all_features.sort((a, b) => b.contrib - a.contrib);

        let html = `
            <div class="explain-dashboard">
                <div class="explain-summary-card glass-panel" style="margin-bottom:20px; padding:15px; border-radius:10px; text-align:center; background: rgba(255,255,255,0.03);">
                    <h4 style="margin:0 0 5px 0; color:var(--text-light);">Similarity Dissection</h4>
                    <p style="margin:0; font-size:0.9rem; color:var(--text-muted);">
                        Mathematical Euclidean Distance: <strong>${Number(data.total_distance).toFixed(2)}</strong>
                        <br><span style="font-size:0.8rem; opacity:0.7;">Análise vetorial (Z-Scores) de onde o ${candidateName} se desvia do ${targetName}</span>
                    </p>
                </div>
                
                <!-- 3 Views Toggle -->
                <div style="display: flex; justify-content: center; gap: 10px; margin-bottom: 20px;">
                    <button id="view-btn-agrupamento" class="btn-toggle active" style="flex:1; padding:8px; border-radius:8px; border:none; background:rgba(255,255,255,0.1); color:white; font-weight:bold; cursor:pointer;">1. Agrupamento (Prós/Contras)</button>
                    <button id="view-btn-divergencia" class="btn-toggle" style="flex:1; padding:8px; border-radius:8px; border:none; background:transparent; color:var(--text-muted); font-weight:bold; cursor:pointer;">2. Custo de Distância (%)</button>
                    <button id="view-btn-brutos" class="btn-toggle" style="flex:1; padding:8px; border-radius:8px; border:none; background:transparent; color:var(--text-muted); font-weight:bold; cursor:pointer;">3. Valores Brutos (Scout)</button>
                </div>

                <!-- VIEW 1: AGRUPAMENTO -->
                <div id="view-agrupamento" class="explain-view">
                    <div class="explain-grid" style="display:grid; grid-template-columns: 1fr 1fr; gap:20px;">
                        <div class="explain-col pros">
                            <div class="explain-col-header" style="margin-bottom:15px; border-bottom:2px solid var(--success); padding-bottom:8px;">
                                <h5 style="margin:0; color:var(--success); display:flex; align-items:center; gap:8px;">
                                    <span style="font-size:1.2rem;">📈</span> Offers More
                                </h5>
                                <span style="font-size:0.75rem; color:var(--text-muted);">What the candidate has above the target</span>
                            </div>
                            <div class="explain-items" style="display:flex; flex-direction:column; gap:8px;">
                                ${pros.slice(0, 10).map(p => `
                                    <div class="explain-item" style="background:rgba(0,0,0,0.2); padding:10px; border-radius:8px; border-left:3px solid var(--success); display:flex; justify-content:space-between; align-items:center;">
                                        <strong style="font-size:0.85rem;" title="${p.feature}">${p.displayFeat}</strong>
                                        <span style="color:var(--success); font-weight:bold; font-size:0.85rem;">+${Math.abs(p.zDiff).toFixed(2)}z</span>
                                    </div>
                                `).join('')}
                                ${pros.length === 0 ? '<p style="font-size:0.8rem; color:var(--text-muted);">No strong advantage.</p>' : ''}
                            </div>
                        </div>
                        
                        <div class="explain-col cons">
                            <div class="explain-col-header" style="margin-bottom:15px; border-bottom:2px solid var(--danger); padding-bottom:8px;">
                                <h5 style="margin:0; color:var(--danger); display:flex; align-items:center; gap:8px;">
                                    <span style="font-size:1.2rem;">📉</span> Offers Less
                                </h5>
                                <span style="font-size:0.75rem; color:var(--text-muted);">What the candidate lacks compared to the target</span>
                            </div>
                            <div class="explain-items" style="display:flex; flex-direction:column; gap:8px;">
                                ${cons.slice(0, 10).map(c => `
                                    <div class="explain-item" style="background:rgba(0,0,0,0.2); padding:10px; border-radius:8px; border-left:3px solid var(--danger); display:flex; justify-content:space-between; align-items:center;">
                                        <strong style="font-size:0.85rem;" title="${c.feature}">${c.displayFeat}</strong>
                                        <span style="color:var(--danger); font-weight:bold; font-size:0.85rem;">-${Math.abs(c.zDiff).toFixed(2)}z</span>
                                    </div>
                                `).join('')}
                                ${cons.length === 0 ? '<p style="font-size:0.8rem; color:var(--text-muted);">No significant drop.</p>' : ''}
                            </div>
                        </div>
                    </div>
                </div>

                <!-- VIEW 2: DIVERGÊNCIA (Custo de Distância) -->
                <div id="view-divergencia" class="explain-view" style="display:none; flex-direction:column; gap:10px;">
                    <div style="display:flex; justify-content:center; margin-bottom:10px; font-size:0.8rem; color:var(--text-muted);">
                        <span>Euclidean Distance Factors (% Contribution)</span>
                    </div>
                    ${all_features.slice(0, 15).map(f => {
                        let isPos = f.zDiff > 0;
                        let w = Math.min(100, f.contrib); // Bar width is now % of distance contributed
                        let color = isPos ? 'var(--success)' : 'var(--danger)';
                        return `
                        <div style="display:flex; align-items:center; font-size:0.8rem;">
                            <div style="flex:1; text-align:right; padding-right:10px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${f.displayFeat}</div>
                            <div style="flex:2; display:flex; align-items:center; position:relative; height:20px;">
                                <!-- middle line -->
                                <div style="position:absolute; left:50%; top:0; bottom:0; width:1px; background:rgba(255,255,255,0.2);"></div>
                                <!-- left bar (cons) -->
                                <div style="flex:1; display:flex; justify-content:flex-end;">
                                    ${!isPos ? `<div style="height:12px; background:${color}; width:${w*2}%; border-radius:4px 0 0 4px;"></div>` : ''}
                                </div>
                                <!-- right bar (pros) -->
                                <div style="flex:1; display:flex; justify-content:flex-start;">
                                    ${isPos ? `<div style="height:12px; background:${color}; width:${w*2}%; border-radius:0 4px 4px 0;"></div>` : ''}
                                </div>
                            </div>
                            <div style="flex:0.5; text-align:left; padding-left:10px; color:${color}; font-weight:bold;">
                                ${f.contrib.toFixed(1)}% <span style="font-size:0.6rem;opacity:0.7;">of dist.</span>
                            </div>
                        </div>
                        `;
                    }).join('')}
                </div>

                <!-- VIEW 3: VALORES BRUTOS -->
                <div id="view-brutos" class="explain-view" style="display:none;">
                    <div style="overflow-x:auto; background:rgba(0,0,0,0.15); border-radius:10px; border:1px solid rgba(255,255,255,0.05);">
                        <table style="width:100%; border-collapse:collapse; font-size:0.85rem; text-align:left;">
                            <thead style="background:rgba(255,255,255,0.03);">
                                <tr>
                                    <th style="padding:12px; font-size:0.75rem; text-transform:uppercase; letter-spacing:1px; color:var(--text-muted); border-bottom:1px solid rgba(255,255,255,0.1);">Original Metric</th>
                                    <th style="padding:12px; font-size:0.75rem; text-transform:uppercase; letter-spacing:1px; color:var(--text-muted); text-align:right; border-bottom:1px solid rgba(255,255,255,0.1);"><span style="opacity:0.7;">Target:</span><br/> <span style="color:#fff; font-size:0.85rem;">${targetName}</span></th>
                                    <th style="padding:12px; font-size:0.75rem; text-transform:uppercase; letter-spacing:1px; color:var(--text-muted); text-align:right; border-bottom:1px solid rgba(255,255,255,0.1);"><span style="opacity:0.7;">Candidate:</span><br/> <span style="color:var(--accent-secondary, #38bdf8); font-size:0.85rem;">${candidateName}</span></th>
                                    <th style="padding:12px; font-size:0.75rem; text-transform:uppercase; letter-spacing:1px; color:var(--text-muted); text-align:right; border-bottom:1px solid rgba(255,255,255,0.1);">Similarity Impact</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${all_features.map((f, i) => {
                                    let isPos = f.rawDiff > 0;
                                    let sign = isPos ? '+' : '';
                                    let diffColor = isPos ? 'var(--success, #10b981)' : (f.rawDiff < 0 ? 'var(--danger, #ef4444)' : 'var(--text-muted)');
                                    let diffStr = !isNaN(f.rawDiff) ? f.rawDiff.toFixed(2).replace(/\.00$/,'') : '-';
                                    let rowBg = i % 2 === 0 ? 'transparent' : 'rgba(255,255,255,0.02)';
                                    
                                    return `
                                    <tr style="background:${rowBg}; border-bottom:1px solid rgba(255,255,255,0.05); transition:background 0.2s;" onmouseover="this.style.background='rgba(255,255,255,0.06)'" onmouseout="this.style.background='${rowBg}'">
                                        <td style="padding:12px; font-weight:600; color:#e2e8f0;">${f.displayFeat}</td>
                                        <td style="padding:12px; text-align:right; color:var(--text-muted); font-family:monospace; font-size:0.95rem;">${f.rawT}</td>
                                        <td style="padding:12px; text-align:right; color:#fff; font-weight:bold; font-family:monospace; font-size:0.95rem;">${f.rawC}</td>
                                        <td style="padding:12px; text-align:right;">
                                            <div style="display:flex; flex-direction:column; align-items:flex-end;">
                                                <span style="font-weight:bold; color:${diffColor}; font-family:monospace; font-size:0.95rem; background:rgba(0,0,0,0.2); padding:2px 6px; border-radius:4px;">${sign}${diffStr}</span>
                                                <span style="font-size:0.7rem; color:var(--text-muted); margin-top:2px;">${f.contrib.toFixed(1)}% of Cost</span>
                                            </div>
                                        </td>
                                    </tr>
                                    `;
                                }).join('')}
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>
        `;

        elExplainModalBody.innerHTML = html;

        // View Toggling Logic
        const btnAgrupamento = document.getElementById('view-btn-agrupamento');
        const btnDivergencia = document.getElementById('view-btn-divergencia');
        const btnBrutos = document.getElementById('view-btn-brutos');
        
        const viewAgrupamento = document.getElementById('view-agrupamento');
        const viewDivergencia = document.getElementById('view-divergencia');
        const viewBrutos = document.getElementById('view-brutos');

        function setView(viewName) {
            btnAgrupamento.style.background = viewName === 'agrupamento' ? 'rgba(255,255,255,0.1)' : 'transparent';
            btnAgrupamento.style.color = viewName === 'agrupamento' ? 'white' : 'var(--text-muted)';
            
            btnDivergencia.style.background = viewName === 'divergencia' ? 'rgba(255,255,255,0.1)' : 'transparent';
            btnDivergencia.style.color = viewName === 'divergencia' ? 'white' : 'var(--text-muted)';
            
            btnBrutos.style.background = viewName === 'brutos' ? 'rgba(255,255,255,0.1)' : 'transparent';
            btnBrutos.style.color = viewName === 'brutos' ? 'white' : 'var(--text-muted)';

            viewAgrupamento.style.display = viewName === 'agrupamento' ? 'block' : 'none';
            viewDivergencia.style.display = viewName === 'divergencia' ? 'flex' : 'none';
            viewBrutos.style.display = viewName === 'brutos' ? 'block' : 'none';
        }

        btnAgrupamento.addEventListener('click', () => setView('agrupamento'));
        btnDivergencia.addEventListener('click', () => setView('divergencia'));
        btnBrutos.addEventListener('click', () => setView('brutos'));

    } catch (e) {
        console.error('Explain modal error:', e);
        elExplainModalBody.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">Failed to load feature breakdown.</p>';
    }
}

// Explain modal close
if (elExplainModalClose) {
    elExplainModalClose.addEventListener('click', () => elExplainModal.classList.add('hidden'));
}
if (elExplainModal) {
    elExplainModal.addEventListener('click', (e) => {
        if (e.target === elExplainModal) elExplainModal.classList.add('hidden');
    });
}

// ────────────────────────────── VIEW TOGGLE ──────────────────────────────
function applyViewMode(mode) {
    currentView = mode;
    localStorage.setItem('som-view-mode', mode);
    elResultsList.classList.toggle('view-cards', mode === 'cards');
    
    if (mode === 'map') {
        elResultsList.classList.add('hidden');
        if (typeof elScrollSentinel !== 'undefined') elScrollSentinel.classList.add('hidden');
        if (typeof elSomMapContainer !== 'undefined') elSomMapContainer.classList.remove('hidden');
        if (typeof renderSomMap === 'function') renderSomMap();
    } else {
        if (typeof elSomMapContainer !== 'undefined') elSomMapContainer.classList.add('hidden');
        elResultsList.classList.remove('hidden');
        if (typeof allResults !== 'undefined' && allResults && allResults.length > BATCH_SIZE && typeof renderedCount !== 'undefined' && renderedCount < allResults.length) {
            if (typeof elScrollSentinel !== 'undefined') elScrollSentinel.classList.remove('hidden');
        }
    }
    if (elViewToggle) {
        elViewToggle.querySelectorAll('.view-toggle-btn').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.view === mode);
        });
    }
}

if (elViewToggle) {
    elViewToggle.addEventListener('click', (e) => {
        const btn = e.target.closest('.view-toggle-btn');
        if (!btn) return;
        applyViewMode(btn.dataset.view);
    });
}



// ────────────────────────────── SOM MAP VIEWER ──────────────────────────────
const elSomMapContainer = document.getElementById('som-map-container');
const elSomMapCanvas = document.getElementById('som-map-canvas');
const elSomMapTooltip = document.getElementById('som-map-tooltip');
const elSomTargetMarker = document.getElementById('som-target-marker');

let currentSomMapData = null;
let mapColors = {};

// Generate a random distinct HSL color for a given cluster ID
function getClusterColor(cid) {
    if (cid === -1) return 'rgba(40, 40, 40, 0.8)'; // Noise/outliers
    if (mapColors[cid]) return mapColors[cid];
    const hue = (cid * 137.508) % 360; // Golden angle for even distribution
    const color = `hsla(${hue}, 70%, 50%, 0.9)`;
    mapColors[cid] = color;
    return color;
}

async function renderSomMap() {
    if (!elModelSelect.value) return;
    
    if (!currentSomMapData) {
        try {
            const res = await fetch(`${API_BASE}/som-grid?model=${elModelSelect.value}`);
            currentSomMapData = await res.json();
            if (currentSomMapData.error) throw new Error(currentSomMapData.error);
        } catch (e) {
            console.error('Failed to load SOM map', e);
            return;
        }
    }

    const data = currentSomMapData;
    const ctx = elSomMapCanvas.getContext('2d');
    
    // Calculate dimensions
    const cellWidth = 14;
    const cellHeight = 14;
    elSomMapCanvas.width = data.width * cellWidth;
    elSomMapCanvas.height = data.height * cellHeight;
    
    ctx.clearRect(0, 0, elSomMapCanvas.width, elSomMapCanvas.height);
    
    // Draw cells
    for (let x = 0; x < data.width; x++) {
        for (let y = 0; y < data.height; y++) {
            const cid = data.clusters[`${x},${y}`];
            if (cid !== undefined) {
                ctx.fillStyle = getClusterColor(cid);
                ctx.fillRect(x * cellWidth, y * cellHeight, cellWidth - 1, cellHeight - 1);
            }
        }
    }

    // Place target marker if we have target coords (use percentages for responsive canvas)
    if (window._targetDetails && window._targetDetails.bmu_x !== undefined) {
        const pctX = ((window._targetDetails.bmu_x + 0.5) / data.width) * 100;
        const pctY = ((window._targetDetails.bmu_y + 0.5) / data.height) * 100;
        elSomTargetMarker.style.left = `${pctX}%`;
        elSomTargetMarker.style.top = `${pctY}%`;
        elSomTargetMarker.classList.remove('hidden');
    } else {
        elSomTargetMarker.classList.add('hidden');
    }

    // Interactive Hover/Click
    elSomMapCanvas.onmousemove = (e) => {
        const rect = elSomMapCanvas.getBoundingClientRect();
        const cssX = e.clientX - rect.left;
        const cssY = e.clientY - rect.top;
        
        const pctX = cssX / rect.width;
        const pctY = cssY / rect.height;
        
        const gridX = Math.floor(pctX * data.width);
        const gridY = Math.floor(pctY * data.height);
        
        const cid = data.clusters[`${gridX},${gridY}`];
        if (cid !== undefined) {
            const label = data.labels[cid] || `Cluster ${cid}`;
            elSomMapTooltip.textContent = `[${gridX}, ${gridY}] ${label}`;
            elSomMapTooltip.style.left = `${cssX}px`;
            elSomMapTooltip.style.top = `${cssY}px`;
            elSomMapTooltip.classList.remove('hidden');
            elSomMapCanvas.style.cursor = 'pointer';
        } else {
            elSomMapTooltip.classList.add('hidden');
            elSomMapCanvas.style.cursor = 'crosshair';
        }
    };
    
    elSomMapCanvas.onmouseleave = () => {
        elSomMapTooltip.classList.add('hidden');
    };

    elSomMapCanvas.onclick = (e) => {
        const rect = elSomMapCanvas.getBoundingClientRect();
        const pctX = (e.clientX - rect.left) / rect.width;
        const pctY = (e.clientY - rect.top) / rect.height;
        const gridX = Math.floor(pctX * data.width);
        const gridY = Math.floor(pctY * data.height);
        openNodeExplorer(gridX, gridY);
    };
}


let nodeRadarChart = null;

async function openNodeExplorer(x, y, forceLimit = null) {
    if (isNaN(x) || isNaN(y)) return;
    
    // Limit overrides
    let currentLimit = forceLimit !== null ? forceLimit : 200;

    elClusterModalTitle.textContent = `Node (${x}, ${y}) Explorer`;
    
    // Only show loading spinner if it's the first open (no forceLimit)
    if (forceLimit === null) {
        elClusterModalBody.innerHTML = '<div class="spinner-container"><div class="spinner"></div><p>Loading DNA and Players...</p></div>';
        elClusterModal.classList.remove('hidden');
    } else {
        // Just show a small loading indicator in the list area
        const listEl = document.getElementById('node-players-list');
        if (listEl) listEl.innerHTML = '<div style="text-align:center; padding:1rem; color:var(--text-muted);">Updating...</div>';
    }

    try {
        const res = await fetch(`${API_BASE}/node-players?model=${elModelSelect.value}&x=${x}&y=${y}&max_results=${currentLimit}`);
        const data = await res.json();
        
        if (!data.players || data.players.length === 0) {
            if (forceLimit === null) {
                elClusterModalBody.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">No players found at this node.</p>';
            } else {
                document.getElementById('node-players-list').innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">No players match this criteria in this node.</p>';
            }
            return;
        }

        // Keep raw data in window for local JS filtering (position, age, season, etc)
        window.currentClusterData = data;
        
        // Extract unique seasons from the players returned in this node
        let uniqueSeasons = [];
        if (data.players) {
            uniqueSeasons = [...new Set(data.players.map(p => p.season).filter(s => s))].sort((a, b) => b.localeCompare(a));
        }
        
        let seasonOptionsHTML = '';
        uniqueSeasons.forEach(s => {
            seasonOptionsHTML += `<option value="${s}">${s}</option>`;
        });
        
        // Build the HTML scaffolding if this is the first open, OR if we want to replace everything.
        // Replacing everything is safer so the DNA updates properly.
        let html = `
            <div class="node-dna-container" style="display: flex; gap: 20px; align-items: flex-start; margin-bottom: 20px; flex-wrap: wrap;">
                <div class="node-dna-bars" id="node-dna-bars-container" style="flex: 1; min-width: 250px; background: rgba(0,0,0,0.2); border-radius: 12px; padding: 15px;">
                    <h4 style="margin-top:0; margin-bottom: 15px; color: var(--accent-light);">⭐ O Perfil ${data.dna ? data.dna.archetype || 'Desconhecido' : 'Desconhecido'}</h4>
                </div>
                <div class="node-filters" style="flex: 1; min-width: 250px; background: rgba(0,0,0,0.2); border-radius: 12px; padding: 15px;">
                    <h4 style="margin-top:0; margin-bottom: 15px; color: var(--accent-light);">Node Filters</h4>
                    
                    <div style="display: flex; gap: 10px; margin-bottom: 12px;">
                        <div style="flex: 1;">
                            <label style="font-size: 0.85rem; color: var(--text-muted);">Seasons (Ctrl+Click)</label>
                            <select id="node-filter-season" multiple size="4" style="width: 100%; background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 8px; border-radius: 4px; overflow-y: auto;">
                                ${seasonOptionsHTML}
                            </select>
                            <div id="selected-seasons-display" style="font-size: 0.75rem; color: var(--accent-light); margin-top: 4px; word-wrap: break-word; min-height: 1.2em;">All Seasons</div>
                        </div>
                        <div style="flex: 1;">
                            <label style="font-size: 0.85rem; color: var(--text-muted);">Top N Results</label>
                            <input type="number" id="node-filter-limit" value="${currentLimit}" min="1" max="1000" style="width: 100%; background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 8px; border-radius: 4px;">
                        </div>
                    </div>

                    <label style="font-size: 0.85rem; color: var(--text-muted);">Position</label>
                    <select id="node-filter-pos" style="width: 100%; background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 8px; border-radius: 4px; margin-bottom: 12px;">
                        <option value="">All</option>
                        <option value="Goalkeeper">Goalkeeper</option>
                        <option value="Center Back">Center Back</option>
                        <option value="Fullback/Wingback">Fullback/Wingback</option>
                        <option value="Defensive Midfielder">Defensive Midfielder</option>
                        <option value="Central Midfielder">Central Midfielder</option>
                        <option value="Attacking Midfielder">Attacking Midfielder</option>
                        <option value="Winger">Winger</option>
                        <option value="Striker">Striker</option>
                    </select>
                    
                    <div style="display: flex; gap: 10px; margin-bottom: 12px;">
                        <div style="flex: 1;">
                            <label style="font-size: 0.85rem; color: var(--text-muted);">Max Age</label>
                            <input type="number" id="node-filter-age" value="45" style="width: 100%; background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 8px; border-radius: 4px;">
                        </div>
                        <div style="flex: 1;">
                            <label style="font-size: 0.85rem; color: var(--text-muted);">Min League Coef (0-1)</label>
                            <input type="number" step="0.1" id="node-filter-coef" value="0.0" style="width: 100%; background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 8px; border-radius: 4px;">
                        </div>
                    </div>
                    
                    <label style="font-size: 0.85rem; color: var(--text-muted);">Sort By</label>
                    <select id="node-filter-sort" style="width: 100%; background: rgba(255,255,255,0.05); color: white; border: 1px solid rgba(255,255,255,0.1); padding: 8px; border-radius: 4px; margin-bottom: 12px;">
                        <option value="coef">League Coefficient</option>
                        <option value="match">% Core Match (DNA)</option>
                    </select>
                </div>
            </div>
            <div id="node-players-list" class="cluster-list" style="max-height: 400px; overflow-y: auto;">
            </div>
        `;
        
        // Preserve local filter states before replacing HTML (if we are refetching)
        let savedPos = '', savedAge = '45', savedCoef = '0.0', savedSort = 'coef', savedSeasons = [];
        if (forceLimit !== null) {
            const elPos = document.getElementById('node-filter-pos');
            if (elPos) savedPos = elPos.value;
            const elAge = document.getElementById('node-filter-age');
            if (elAge) savedAge = elAge.value;
            const elCoef = document.getElementById('node-filter-coef');
            if (elCoef) savedCoef = elCoef.value;
            const elSort = document.getElementById('node-filter-sort');
            if (elSort) savedSort = elSort.value;
            const elSeason = document.getElementById('node-filter-season');
            if (elSeason) savedSeasons = Array.from(elSeason.selectedOptions).map(o => o.value);
        }

        elClusterModalBody.innerHTML = html;
        
        // Restore local filter states
        if (forceLimit !== null) {
            document.getElementById('node-filter-pos').value = savedPos;
            document.getElementById('node-filter-age').value = savedAge;
            document.getElementById('node-filter-coef').value = savedCoef;
            document.getElementById('node-filter-sort').value = savedSort;
            const elSeason = document.getElementById('node-filter-season');
            if (elSeason) {
                Array.from(elSeason.options).forEach(opt => {
                    if (savedSeasons.includes(opt.value)) opt.selected = true;
                });
            }
        }

        // Add event listeners to local JS filters
        ['node-filter-pos', 'node-filter-age', 'node-filter-coef', 'node-filter-sort', 'node-filter-season'].forEach(id => {
            document.getElementById(id).addEventListener('change', renderNodePlayers);
        });
        document.getElementById('node-filter-pos').addEventListener('keyup', renderNodePlayers);
        document.getElementById('node-filter-age').addEventListener('keyup', renderNodePlayers);
        document.getElementById('node-filter-coef').addEventListener('keyup', renderNodePlayers);

        // Add event listeners to API-fetching filters
        const refetchHandler = () => {
            const newLimit = parseInt(document.getElementById('node-filter-limit').value) || 200;
            openNodeExplorer(x, y, newLimit);
        };
        document.getElementById('node-filter-limit').addEventListener('change', refetchHandler); // For arrows
        // Debounce typing for limit input
        let typingTimer;
        document.getElementById('node-filter-limit').addEventListener('keyup', () => {
            clearTimeout(typingTimer);
            typingTimer = setTimeout(refetchHandler, 500);
        });

        // Render Horizontal Bars for Node DNA & Action Tags 2.0
        if (data.dna && data.dna.labels && data.dna.labels.length > 0) {
            
            // 1. Scout Verdict
            let verdictHtml = '';
            if (data.dna.verdict) {
                verdictHtml = `
                    <div style="background: rgba(255,255,255,0.03); border-left: 3px solid var(--accent-primary); padding: 12px; border-radius: 6px; margin-bottom: 15px; font-size: 0.85rem; color: var(--text-light); line-height: 1.4;">
                        <strong>Algorithm Verdict:</strong><br>
                        <span style="color: var(--text-muted);">${data.dna.verdict}</span>
                    </div>
                `;
            }

            // 2. Action Tags HTML
            let tagsHtml = '<div id="dna-view-tags" style="display: flex; flex-direction: column; gap: 8px;">';
            if (data.dna.tags) {
                for (let i = 0; i < data.dna.tags.length; i++) {
                    let tagObj = data.dna.tags[i];
                    let text = typeof tagObj === 'string' ? tagObj : tagObj.text;
                    let isNeg = typeof tagObj === 'string' ? false : tagObj.is_negative;
                    let isSuper = typeof tagObj === 'string' ? false : tagObj.is_super;
                    
                    let bgColor, borderColor, textColor, shadow;
                    if (isSuper && !isNeg) {
                        // Super Force (Premium Gold)
                        bgColor = 'rgba(212, 175, 55, 0.15)'; 
                        borderColor = 'rgba(212, 175, 55, 0.5)';
                        textColor = '#fde047';
                        shadow = '0 0 12px rgba(212, 175, 55, 0.25)';
                    } else if (!isSuper && !isNeg) {
                        // Standard Force (Emerald)
                        bgColor = 'rgba(16, 185, 129, 0.1)';
                        borderColor = 'rgba(16, 185, 129, 0.3)';
                        textColor = '#34d399';
                        shadow = 'none';
                    } else if (!isSuper && isNeg) {
                        // Standard Weakness (Red)
                        bgColor = 'rgba(239, 68, 68, 0.1)';
                        borderColor = 'rgba(239, 68, 68, 0.3)';
                        textColor = '#f87171';
                        shadow = 'none';
                    } else if (isSuper && isNeg) {
                        // Super Weakness (Deep Red Glow)
                        bgColor = 'rgba(153, 27, 27, 0.2)'; 
                        borderColor = 'rgba(220, 38, 38, 0.6)';
                        textColor = '#fca5a5';
                        shadow = '0 0 12px rgba(220, 38, 38, 0.3)';
                    }

                    tagsHtml += `
                        <div style="background: ${bgColor}; border: 1px solid ${borderColor}; box-shadow: ${shadow}; border-radius: 8px; padding: 10px; color: ${textColor}; font-weight: bold; font-size: 0.9rem; display: flex; align-items: center; justify-content: center; text-align: center; transition: all 0.3s;">
                            ${text}
                        </div>
                    `;
                }
            }
            tagsHtml += '</div>';

            // 3. Z-Scores HTML
            let zScoresHtml = '<div id="dna-view-zscores" style="display: none; flex-direction: column; gap: 8px; max-height: 250px; overflow-y: auto; padding-right: 5px;">';
            let zLabels = data.dna.all_z_scores ? data.dna.all_z_scores.labels : data.dna.labels;
            let zVals = data.dna.all_z_scores ? data.dna.all_z_scores.values : data.dna.averages;
            for (let i = 0; i < zLabels.length; i++) {
                let label = zLabels[i].replace(/_/g, ' ').toUpperCase();
                let zScore = zVals[i] || 0;
                let barColor = zScore >= 1.5 ? '#fde047' : (zScore >= 0.8 ? '#34d399' : (zScore > -0.8 ? '#9ca3af' : (zScore > -1.5 ? '#f87171' : '#fca5a5')));
                let widthPct = Math.max(5, Math.min(100, (Math.abs(zScore) / 3) * 100));
                let formattedZ = zScore > 0 ? '+' + zScore.toFixed(2) : zScore.toFixed(2);
                
                zScoresHtml += `
                    <div class="dna-bar-row" style="display: flex; flex-direction: column; gap: 4px;">
                        <div style="display: flex; justify-content: space-between; font-size: 0.75rem; color: var(--text-muted);">
                            <span>${label}</span>
                            <span style="color: ${barColor}; font-weight: bold;">${formattedZ}</span>
                        </div>
                        <div style="width: 100%; background: rgba(255,255,255,0.1); border-radius: 4px; height: 8px; overflow: hidden;">
                            <div style="width: ${widthPct}%; background: ${barColor}; height: 100%; border-radius: 4px;"></div>
                        </div>
                    </div>
                `;
            }
            zScoresHtml += '</div>';

            // 4. Radar Chart HTML
            let radarHtml = `
                <div id="dna-view-radar" style="display: none; justify-content: center; align-items: center; padding: 15px; min-height: 350px;">
                    <canvas id="dnaRadarChart" width="350" height="350"></canvas>
                </div>
            `;

            let toggleHtml = `
                <div style="display: flex; justify-content: center; margin-bottom: 15px; background: rgba(255,255,255,0.05); padding: 4px; border-radius: 8px; gap:4px;">
                    <button id="dna-btn-tags" style="flex: 1; padding: 6px 10px; background: rgba(255,255,255,0.1); border: none; border-radius: 6px; color: white; cursor: pointer; font-size: 0.75rem; font-weight: bold; transition: all 0.2s;">Tags</button>
                    <button id="dna-btn-radar" style="flex: 1; padding: 6px 10px; background: transparent; border: none; border-radius: 6px; color: var(--text-muted); cursor: pointer; font-size: 0.75rem; font-weight: bold; transition: all 0.2s;">Radar</button>
                    <button id="dna-btn-zscores" style="flex: 1; padding: 6px 10px; background: transparent; border: none; border-radius: 6px; color: var(--text-muted); cursor: pointer; font-size: 0.75rem; font-weight: bold; transition: all 0.2s;">Z-Scores</button>
                </div>
            `;

            const barsContainer = document.getElementById('node-dna-bars-container');
            if (barsContainer) {
                // Remove initial content if needed, but we keep the title
                let h4 = barsContainer.querySelector('h4');
                barsContainer.innerHTML = '';
                if(h4) barsContainer.appendChild(h4);

                barsContainer.innerHTML += verdictHtml + toggleHtml + tagsHtml + radarHtml + zScoresHtml;
                
                let chartInstance = null;

                const btnTags = document.getElementById('dna-btn-tags');
                const btnRadar = document.getElementById('dna-btn-radar');
                const btnZScores = document.getElementById('dna-btn-zscores');

                const viewTags = document.getElementById('dna-view-tags');
                const viewRadar = document.getElementById('dna-view-radar');
                const viewZScores = document.getElementById('dna-view-zscores');

                function setDnaView(view) {
                    btnTags.style.background = view === 'tags' ? 'rgba(255,255,255,0.1)' : 'transparent';
                    btnTags.style.color = view === 'tags' ? 'white' : 'var(--text-muted)';
                    
                    btnRadar.style.background = view === 'radar' ? 'rgba(255,255,255,0.1)' : 'transparent';
                    btnRadar.style.color = view === 'radar' ? 'white' : 'var(--text-muted)';

                    btnZScores.style.background = view === 'zscores' ? 'rgba(255,255,255,0.1)' : 'transparent';
                    btnZScores.style.color = view === 'zscores' ? 'white' : 'var(--text-muted)';

                    viewTags.style.display = view === 'tags' ? 'flex' : 'none';
                    viewRadar.style.display = view === 'radar' ? 'flex' : 'none';
                    viewZScores.style.display = view === 'zscores' ? 'flex' : 'none';

                    // Initialize chart lazily if radar is selected
                    if (view === 'radar' && !chartInstance && typeof Chart !== 'undefined') {
                        const ctx = document.getElementById('dnaRadarChart').getContext('2d');
                        // Take top 6 absolute metrics for radar to avoid crowding
                        const radarLabels = zLabels.slice(0, 6).map(l => l.replace(/_/g, ' ').toUpperCase());
                        const radarData = zVals.slice(0, 6).map(v => Math.max(0, v + 3)); // Normalize Z-score (-3 to 3) to 0-6 range for radar

                        chartInstance = new Chart(ctx, {
                            type: 'radar',
                            data: {
                                labels: radarLabels,
                                datasets: [{
                                    label: 'Node DNA (Z-Score + 3)',
                                    data: radarData,
                                    backgroundColor: 'rgba(59, 130, 246, 0.2)',
                                    borderColor: 'rgba(59, 130, 246, 0.8)',
                                    pointBackgroundColor: 'rgba(59, 130, 246, 1)',
                                    pointBorderColor: '#fff',
                                    pointHoverBackgroundColor: '#fff',
                                    pointHoverBorderColor: 'rgba(59, 130, 246, 1)'
                                }]
                            },
                            options: {
                                responsive: true,
                                maintainAspectRatio: false,
                                plugins: { legend: { display: false } },
                                scales: {
                                    r: {
                                        angleLines: { color: 'rgba(255, 255, 255, 0.1)' },
                                        grid: { color: 'rgba(255, 255, 255, 0.1)' },
                                        pointLabels: { color: 'rgba(255, 255, 255, 0.85)', font: { size: 11, weight: 'bold' } },
                                        ticks: { display: false, min: 0, max: 6 }
                                    }
                                }
                            }
                        });
                    }
                }

                btnTags.addEventListener('click', () => setDnaView('tags'));
                btnRadar.addEventListener('click', () => setDnaView('radar'));
                btnZScores.addEventListener('click', () => setDnaView('zscores'));
            }
        }
        
        // Initial Render of the list
        renderNodePlayers();
        
    } catch (e) {
        console.error('Node explorer error:', e);
        elClusterModalBody.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:2rem;">Failed to load node data.</p>';
    }
}

function renderNodePlayers() {
    const data = window.currentClusterData;
    if (!data) return;
    
    const posFilter = document.getElementById('node-filter-pos').value.toLowerCase();
    
    const seasonSelect = document.getElementById('node-filter-season');
    const selectedSeasons = seasonSelect ? Array.from(seasonSelect.selectedOptions).map(o => o.value) : [];
    
    const displayDiv = document.getElementById('selected-seasons-display');
    if (displayDiv) {
        displayDiv.textContent = selectedSeasons.length > 0 ? selectedSeasons.join(', ') : 'All Seasons';
    }
    
    const maxAge = parseFloat(document.getElementById('node-filter-age').value) || 100;
    const minCoef = parseFloat(document.getElementById('node-filter-coef').value) || 0;
    const sortFilter = document.getElementById('node-filter-sort') ? document.getElementById('node-filter-sort').value : 'coef';
    
    const listContainer = document.getElementById('node-players-list');
    
    // Filter
    let filtered = data.players.filter(p => {
        const pPos = (p.position_group || p.primary_position || p.position || "").toLowerCase();
        if (posFilter && !pPos.includes(posFilter)) return false;
        if (selectedSeasons.length > 0 && !selectedSeasons.includes(p.season)) return false;
        if (p.age && p.age > maxAge) return false;
        if (p.League_Coef !== undefined && p.League_Coef < minCoef) return false;
        return true;
    });
    
    if (filtered.length === 0) {
        listContainer.innerHTML = '<p style="color:var(--text-muted); text-align:center; padding:1rem;">No players match the filters.</p>';
        return;
    }
    
    if (sortFilter === 'match') {
        filtered.sort((a, b) => (b.core_match || 0) - (a.core_match || 0));
    } else {
        filtered.sort((a, b) => (b.League_Coef || 0) - (a.League_Coef || 0));
    }
    
    let html = `<p class="cluster-count" style="margin-bottom: 10px;">Showing ${filtered.length} players (Sorted by ${sortFilter === 'match' ? '% Core Match' : 'League Coef'})</p>`;
    
    filtered.forEach((p, idx) => {
        // Expandable Accordion Item
        const coefStr = p.League_Coef !== undefined ? p.League_Coef.toFixed(2) : "?";
        html += `
            <div class="cluster-player-row glass-panel" style="margin-bottom: 10px; cursor: pointer; transition: all 0.2s;" onclick="this.nextElementSibling.classList.toggle('hidden'); this.style.transform = this.style.transform === 'scale(1.02)' ? 'scale(1)' : 'scale(1.02)'">
                ${teamAvatar(p.team_within_selected_timeframe || p.team_timeframe || p.team || 'Unknown', p.competition)}
                <div class="cluster-player-info" style="flex: 1; display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <div class="cluster-player-name" style="font-size: 1.1rem; font-weight: bold; color: white;">${p.name || p.player || 'Unknown'}</div>
                        <div class="cluster-player-meta" style="color: var(--text-muted); font-size: 0.9rem;">
                            ${p.team_within_selected_timeframe || p.team_timeframe || p.team || '?'} &bull; ${p.competition || '?'} &bull; ${p.season || '?'} &bull; ${p.primary_position || '?'} &bull; Age: ${p.age || '?'}
                        </div>
                    </div>
                    <div style="text-align: right;">
                        <div style="color: var(--accent-light); font-weight: bold;">Coef: ${coefStr}</div>
                        ${p.core_match ? `<div style="font-size:0.75rem; color: #10b981; font-weight: bold;">&#127919; ${p.core_match}% Core Match</div>` : ''}
                        ${p.contract_expires ? `<div style="font-size:0.75rem; color: var(--text-muted);">📋 ${p.contract_expires.substring(0, 7)}</div>` : ''}
                    </div>
                </div>
            </div>
            
            <div class="cluster-player-details hidden" style="background: rgba(0,0,0,0.3); border-radius: 8px; padding: 15px; margin-bottom: 15px; border-left: 3px solid var(--accent-light);">
                <div style="display: flex; gap: 15px; align-items: center; flex-wrap: wrap;">
                    <div style="flex: 1; min-width: 200px;">
                        <h5 style="margin: 0 0 10px 0; color: white;">DNA Match</h5>
                        ${(!p.features || Object.keys(p.features).length === 0) ? '<span style="color:var(--text-muted); font-size:0.8rem;">DNA Profile unavailable.</span>' : Object.keys(p.features).map(f => {
                            const val = parseFloat(p.features[f]);
                            const color = val > 1.5 ? '#10b981' : val < -1.5 ? '#ef4444' : '#f59e0b';
                            return `<div style="display: flex; justify-content: space-between; font-size: 0.8rem; margin-bottom: 4px;">
                                        <span style="color: var(--text-muted);">${f.replace(/_/g, ' ')}</span>
                                        <span style="color: ${color}; font-weight: bold;">${val > 0 ? '+'+val.toFixed(2) : val.toFixed(2)}</span>
                                    </div>`;
                        }).join('')}
                    </div>
                    ${new URLSearchParams(window.location.search).get('athlete_mode') === 'true' ? '' : `
                    <div style="text-align: right;">
                        <a href="report.html?id=${p.wyscout_id}&team=${encodeURIComponent(p.team_timeframe || p.team || '')}" target="_blank" style="display: inline-block; background: var(--accent-gradient); padding: 8px 15px; border-radius: 6px; color: white; text-decoration: none; font-weight: 500; font-size: 0.9rem;">
                            Open Deep Scout &rarr;
                        </a>
                    </div>
                    `}
                </div>
            </div>
        `;
    });
    
    listContainer.innerHTML = html;
}




document.addEventListener('DOMContentLoaded', init);
