document.addEventListener('DOMContentLoaded', async () => {
    const pathParts = window.location.pathname.split('/');
    const wyscoutId = pathParts[pathParts.length - 1];

    if (!wyscoutId || isNaN(wyscoutId)) {
        document.getElementById('loader').innerHTML = '<p>Jogador InvÃ¡lido.</p>';
        return;
    }

    // Tab Navigation
    const navItems = document.querySelectorAll('.nav-item');
    const tabPanes = document.querySelectorAll('.tab-pane');

    navItems.forEach(item => {
        item.addEventListener('click', () => {
            navItems.forEach(nav => nav.classList.remove('active'));
            tabPanes.forEach(tab => tab.classList.remove('active'));
            
            item.classList.add('active');
            const targetId = `tab-${item.getAttribute('data-tab')}`;
            document.getElementById(targetId).classList.add('active');
        });
    });

    let playerData = null;

    // Check URL params for pre-selected team/season
    const urlParams = new URLSearchParams(window.location.search);
    let selectedTeam = urlParams.get('team');
    let selectedSeason = urlParams.get('season');

    // Fetch records to see if there are multiple teams/seasons
    try {
        const recordsRes = await fetch(`/api/datascouting/player/${wyscoutId}/records`);
        if (recordsRes.ok) {
            const recordsData = await recordsRes.json();
            const records = recordsData.records;
            
            if (records && records.length > 1 && (!selectedTeam || !selectedSeason)) {
                document.getElementById('loader').style.display = 'none';
                const options = {};
                records.forEach(r => {
                    options[`${r.Team}|${r.Season}`] = `${r.Team} (${r.Season} - ${r.Competition})`;
                });
                
                const { value: choice } = await Swal.fire({
                    title: 'Select Player Record',
                    text: 'This player has multiple records. Please select which one to view.',
                    input: 'select',
                    inputOptions: options,
                    inputPlaceholder: 'Select a team and season',
                    showCancelButton: false,
                    allowOutsideClick: false,
                    confirmButtonText: 'View Profile',
                    background: '#1e293b',
                    color: '#fff'
                });
                
                if (choice) {
                    const [team, season] = choice.split('|');
                    window.location.href = `/player/${wyscoutId}?team=${encodeURIComponent(team)}&season=${encodeURIComponent(season)}`;
                    return; // Stop execution
                }
                
                document.getElementById('loader').style.display = 'flex';
            }
        }
    } catch (e) {
        console.error("Failed to fetch player records", e);
    }

    // Load Player Data
    try {
        let apiUrl = `/api/datascouting/player/${wyscoutId}`;
        const queryParts = [];
        if (selectedTeam) queryParts.push(`team=${encodeURIComponent(selectedTeam)}`);
        if (selectedSeason) queryParts.push(`season=${encodeURIComponent(selectedSeason)}`);
        if (queryParts.length > 0) apiUrl += '?' + queryParts.join('&');
        
        const response = await fetch(apiUrl);
        if (!response.ok) throw new Error("Player not found");
        const respData = await response.json();
        playerData = respData.player || respData; // Handle if it's wrapped in 'player' key
        
        document.getElementById('player-name').innerText = playerData.Player || 'Unknown Player';
        document.getElementById('player-details').innerText = `${playerData['Primary position']} • ${playerData.Team} • ${playerData.Age} years`;
        
        const primaryPos = playerData['Primary position'] || '';
        if (primaryPos.includes('GK') || primaryPos.includes('Goalkeeper')) {
            const adnBtn = document.querySelector('.nav-item[data-tab="adn"]');
            if (adnBtn) adnBtn.style.display = 'none';
        }
        
        // Club logo logic: The user requested only club logos to avoid photo issues
        const teamStr = playerData.Team.replace(/\s+/g, '-').toLowerCase();
        document.getElementById('club-logo').src = `/api/data/logo/${encodeURIComponent(playerData.Team)}?comp=${encodeURIComponent(playerData.Competition || '')}`;
        
        // Setup IFrames with player pre-selected using the CORRECT URL parameters for each module
        const encodedPlayer = encodeURIComponent(playerData.Player);
        const encodedTeam = encodeURIComponent(playerData.Team);
        const encodedSeason = encodeURIComponent(playerData.Season || '');
            // Easy Scout uses ?id=, ?team=, and ?season=
        document.getElementById('cartao-content').innerHTML = `
            <iframe src="/report.html?id=${wyscoutId}&team=${encodedTeam}&season=${encodedSeason}&hide_sidebar=true&v=4"></iframe>
        `;
        
        // SOM Engine uses ?id= and ?player= (and we add team and season)
        document.getElementById('adn-content').innerHTML = `
            <iframe src="/som_engine.html?id=${wyscoutId}&player=${encodedPlayer}&team=${encodedTeam}&season=${encodedSeason}&hide_sidebar=true&athlete_mode=true&v=5"></iframe>
        `;
        
        // H2H Showcase uses ?playerA= (and we add teamA and seasonA)
        document.getElementById('h2h-content').innerHTML = `
            <iframe src="/h2h.html?playerA=${wyscoutId}&teamA=${encodedTeam}&seasonA=${encodedSeason}&hide_sidebar=true&v=5"></iframe>
        `;
        
        loadRanks();
        loadMoneyball();

        document.getElementById('loader').style.display = 'none';
        document.getElementById('app').style.display = 'flex';
        
    } catch (err) {
        console.error(err);
        document.getElementById('loader').innerHTML = '<p>Error loading player data.</p>';
    }

    // Ranks Loading
    async function loadRanks(ageFilter = '') {
        const container = document.getElementById('ranks-content');
        container.innerHTML = '<div style="text-align:center; padding: 2rem;"><i class="fas fa-spinner fa-spin fa-2x"></i><p>Calculating...</p></div>';
        
        try {
            let url = `/api/scoring/player_rank?wyscout_id=${wyscoutId}&team=${encodeURIComponent(playerData.Team || '')}&season=${encodeURIComponent(playerData.Season || '')}`;
            if (ageFilter) {
                url += `&age_filter=${ageFilter}`;
            }
            const res = await fetch(url);
            const data = await res.json();
            
            const results = data.results || [];
            if (results.length === 0) {
                container.innerHTML = '<p style="text-align:center; padding:2rem; color:var(--text-muted);">Sem dados de rank para este jogador.</p>';
                return;
            }
            
            // Sort by country rank raw ascending (best first)
            results.sort((a, b) => (a.country_raw_rank || 9999) - (b.country_raw_rank || 9999));
            
            let html = '';
            for (let r of results) {
                // Formatting helper
                const getRankDisplay = (rank, total) => {
                    if (!rank || !total) return '-';
                    const pct = rank / total;
                    let colorClass = '';
                    if (pct <= 0.1) colorClass = 'gold';
                    else if (pct <= 0.3) colorClass = 'green';
                    else if (pct <= 0.5) colorClass = 'blue';
                    return `<strong class="${colorClass}">#${rank}</strong><span>de ${total}</span>`;
                };

                html += `
                    <div class="rank-item">
                        <div class="rank-header">
                            <h3>${r.template}</h3>
                            <span class="rank-badge">${r.league_score ? r.league_score.toFixed(1) : '-'} Score</span>
                        </div>
                        <div class="rank-stats">
                            <div class="stat-box">
                                <span>League (${data.competition})</span>
                                ${getRankDisplay(r.league_rank, r.league_total)}
                            </div>
                            <div class="stat-box">
                                <span>Country (Without Coef)</span>
                                ${getRankDisplay(r.country_raw_rank, r.country_raw_total)}
                            </div>
                            <div class="stat-box">
                                <span>Country (With Coef)</span>
                                ${getRankDisplay(r.country_rank, r.country_total)}
                            </div>
                        </div>
                    </div>
                `;
            }
            
            container.innerHTML = html;
        } catch (err) {
            console.error(err);
            container.innerHTML = '<p style="text-align:center; padding:2rem; color:red;">Error loading Ranks.</p>';
        }
    }

    document.getElementById('apply-age-btn').addEventListener('click', () => {
        const val = document.getElementById('rank-age-filter').value;
        loadRanks(val);
    });
    
    document.getElementById('rank-age-filter').addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            loadRanks(e.target.value);
        }
    });
    // Moneyball Identities Loading
    async function loadMoneyball(ageFilter = '', selectedLeagues = []) {
        const container = document.getElementById('moneyball-content');
        container.innerHTML = '<div style="text-align:center; padding: 2rem;"><i class="fas fa-spinner fa-spin fa-2x"></i><p>Calculating...</p></div>';
        
        try {
            let url = `/api/moneyball/player_tactical_identities?wyscout_id=${wyscoutId}&team=${encodeURIComponent(playerData.Team || '')}&season=${encodeURIComponent(playerData.Season || '')}&min_minutes=900&cb=${new Date().getTime()}`;
            if (ageFilter) {
                url += `&age_filter=${ageFilter}`;
            }
            if (selectedLeagues && selectedLeagues.length > 0) {
                url += `&leagues=${encodeURIComponent(selectedLeagues.join(','))}`;
            }
            
            const res = await fetch(url);
            const data = await res.json();
            
            // Build the global league checkboxes if not built yet or to refresh
            if (data.country_leagues) {
                const leagueContainer = document.getElementById('moneyball-global-leagues');
                // Preserve checked state if existing
                const existingCheckboxes = document.querySelectorAll('.global-league-cb');
                const checkedLeagues = new Set(Array.from(existingCheckboxes).filter(cb => cb.checked).map(cb => cb.value));
                
                let cbHtml = '';
                data.country_leagues.forEach(l => {
                    const isChecked = existingCheckboxes.length === 0 || checkedLeagues.has(l) ? 'checked' : '';
                    cbHtml += `
                        <label style="display:flex; align-items:center; gap:5px; color:var(--text-primary); font-size:0.85rem; cursor:pointer; background:rgba(255,255,255,0.05); padding: 4px 8px; border-radius: 4px; border: 1px solid rgba(255,255,255,0.1);">
                            <input type="checkbox" class="global-league-cb" value="${l}" ${isChecked} onchange="window.applyFilters()">
                            ${l}
                        </label>
                    `;
                });
                leagueContainer.innerHTML = cbHtml;
            }
            
            const results = data.identities || [];
            if (results.length === 0) {
                container.innerHTML = '<p style="text-align:center; padding:2rem; color:var(--text-muted);">Sem perfis de jogo disponíveis para esta posição (com o mínimo de 900 min e filtros de idade).</p>';
                return;
            }
            
            let html = '';
            for (let r of results) {
                const pct = r.country_raw_rank / r.country_total;
                let colorClass = 'gray';
                if (pct <= 0.1) colorClass = 'gold';
                else if (pct <= 0.3) colorClass = 'green';
                else if (pct <= 0.5) colorClass = 'blue';

                html += `
                    <div class="rank-item moneyball-card" data-identity="${r.name}" style="cursor: pointer; transition: transform 0.2s;">
                        <div class="rank-header">
                            <h3>${r.name}</h3>
                            <span class="rank-badge">${r.score ? r.score.toFixed(2) : '-'} Score</span>
                        </div>
                        <p style="color:var(--text-muted); font-size: 0.9rem; margin-top:-5px; margin-bottom:15px; border-bottom: 1px solid rgba(255,255,255,0.1); padding-bottom: 10px;">${r.description}</p>
                        <div class="rank-stats">
                            <div class="stat-box">
                                <span>Country</span>
                                <strong class="${colorClass}">#${r.country_raw_rank}</strong><span>of ${r.country_total}</span>
                            </div>
                        </div>
                        <div style="text-align: right; margin-top: 10px;">
                            <span style="font-size: 0.8rem; color: var(--accent-primary);"><i class="fas fa-list-ol"></i> View Leaderboard</span>
                        </div>
                    </div>
                `;
            }
            container.innerHTML = `<div style="width: 100%; text-align: center; margin-bottom: 20px;"><span style="color:var(--accent-primary); font-size: 1.2rem; font-weight: bold;">Perfis Moneyball: ${results.length}</span></div>` + html;
            
            // Add click listeners to cards
            document.querySelectorAll('.moneyball-card').forEach(card => {
                card.addEventListener('click', async (e) => {
                    const identity = e.currentTarget.getAttribute('data-identity');
                    openMoneyballLeaderboard(identity);
                });
            });
            
        } catch (err) {
            console.error(err);
            container.innerHTML = '<p style="text-align:center; color:red;">Error loading identities.</p>';
        }
    }

    function applyFilters() {
        const ageVal = document.getElementById('moneyball-age-filter').value;
        const checkboxes = document.querySelectorAll('.global-league-cb');
        const selectedLeagues = Array.from(checkboxes).filter(cb => cb.checked).map(cb => cb.value);
        
        loadMoneyball(ageVal, selectedLeagues);
        if (document.getElementById('moneyball-modal').style.display === 'flex') {
            window.renderLeaderboard();
        }
    }
    window.applyFilters = applyFilters;

    document.getElementById('apply-moneyball-age-btn').addEventListener('click', applyFilters);
    
    document.getElementById('moneyball-age-filter').addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            applyFilters();
        }
    });

    let currentLeaderboardData = [];
    
    function renderLeaderboard() {
        const listContainer = document.getElementById('moneyball-modal-list');
        const ageFilter = parseInt(document.getElementById('moneyball-age-filter').value) || null;
        
        const checkboxes = document.querySelectorAll('.global-league-cb');
        const selectedLeagues = Array.from(checkboxes).filter(cb => cb.checked).map(cb => cb.value);
        
        let filtered = currentLeaderboardData || [];
        
        if (ageFilter) {
            filtered = filtered.filter(r => (r.age || 100) <= ageFilter || r.wyscout_id == wyscoutId);
        }
        if (selectedLeagues.length > 0) {
            filtered = filtered.filter(r => selectedLeagues.includes(r.competition));
        }
        
        if (filtered.length > 0) {
            let html = '';
            filtered.forEach((r, idx) => {
                const isCurrentPlayer = (r.wyscout_id == wyscoutId);
                const rowClass = isCurrentPlayer ? 'cluster-player-row active-player' : 'cluster-player-row';
                const logoHtml = `<img src="/api/data/logo/${encodeURIComponent(r.team)}" style="width: 32px; height: 32px; object-fit: contain; background: rgba(255,255,255,0.05); border-radius: 4px; padding: 2px;">`;
                
                html += `
                    <div class="${rowClass}">
                        <div style="font-weight:bold; color:var(--text-muted); width: 35px; text-align:right; font-size: 0.9rem;">#${idx + 1}</div>
                        ${logoHtml}
                        <div class="cluster-player-info" style="flex-grow: 1;">
                            <div class="cluster-player-name">${r.player}</div>
                            <div class="cluster-player-meta">${r.team} &bull; ${r.competition} &bull; ${r.age || '-'} anos</div>
                        </div>
                        <div style="font-weight:bold; color:var(--accent-primary); font-size:1.1rem; text-align: right;">
                            ${r.score.toFixed(2)}
                        </div>
                    </div>
                `;
            });
            listContainer.innerHTML = html;
        } else {
            listContainer.innerHTML = '<p style="text-align:center; padding:2rem; color:var(--text-muted);">No players found for the selected filters.</p>';
        }
    }
    
    // Make renderLeaderboard available globally so onchange can call it easily, or just attach event listeners.
    window.renderLeaderboard = renderLeaderboard;

    async function openMoneyballLeaderboard(identity) {
        const modal = document.getElementById('moneyball-modal');
        const listContainer = document.getElementById('moneyball-modal-list');
        const title = document.getElementById('moneyball-modal-title');
        
        modal.style.display = 'flex';
        title.innerText = identity;
        listContainer.innerHTML = '<div style="text-align:center; padding: 2rem;"><i class="fas fa-spinner fa-spin fa-2x"></i></div>';
        
        try {
            // Fetch everything for this identity
            let url = `/api/moneyball/tactical_identity_leaderboard?wyscout_id=${wyscoutId}&identity_name=${encodeURIComponent(identity)}&min_minutes=900&cb=${new Date().getTime()}`;
            
            const res = await fetch(url);
            const data = await res.json();
            
            if (data.leaderboard && data.leaderboard.length > 0) {
                currentLeaderboardData = data.leaderboard;
                renderLeaderboard();
            } else {
                currentLeaderboardData = [];
                listContainer.innerHTML = '<p style="text-align:center; padding:2rem; color:var(--text-muted);">No players found.</p>';
            }
        } catch (err) {
            console.error(err);
            listContainer.innerHTML = '<p style="text-align:center; color:red;">Error loading leaderboard.</p>';
        }
    }

    document.getElementById('close-moneyball-modal').addEventListener('click', () => {
        document.getElementById('moneyball-modal').style.display = 'none';
    });

    document.getElementById('info-btn').addEventListener('click', () => {
        Swal.fire({
            title: 'Profile Info',
            text: 'This is your personal hub generated by Elemento AI. Here you can access your season card, compare with others, and see your rank.',
            icon: 'info',
            background: '#1e293b',
            color: '#fff',
            confirmButtonColor: '#00d2ff'
        });
    });
});
