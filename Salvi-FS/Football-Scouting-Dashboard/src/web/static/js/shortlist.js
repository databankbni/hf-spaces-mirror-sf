let userShortlists = {};
let currentActiveList = 'Main Shortlist';

document.addEventListener('DOMContentLoaded', async () => {
    const loading = document.getElementById('loading');
    const errorMsg = document.getElementById('error-msg');

    try {
        const res = await fetch('/api/shortlist/my');
        if (res.status === 403) {
            loading.style.display = 'none';
            errorMsg.style.display = 'block';
            errorMsg.innerHTML = 'Shortlists are not available for Guest users. Please log in with a registered account.';
            return;
        }
        
        if (!res.ok) throw new Error('Failed to fetch shortlist');
        
        const data = await res.json();
        userShortlists = data.shortlists || {};
        
        loading.style.display = 'none';
        
        if (Object.keys(userShortlists).length === 0) {
            userShortlists = {"Main Shortlist": []};
        }
        
        // Find first list with items, or default to Main Shortlist
        if (!userShortlists[currentActiveList]) {
            currentActiveList = Object.keys(userShortlists)[0];
        }
        
        renderSidebar();
        renderTable();
        
    } catch (err) {
        console.error(err);
        loading.style.display = 'none';
        errorMsg.style.display = 'block';
        errorMsg.textContent = 'Failed to load shortlist. Please try again.';
    }
});

function renderSidebar() {
    const sidebar = document.getElementById('sidebar-lists');
    sidebar.innerHTML = `
        <h3 style="margin:0; padding-bottom:10px; border-bottom:1px solid var(--border-color); color:var(--accent-secondary);">My Lists</h3>
    `;
    
    for (const listName of Object.keys(userShortlists)) {
        const btn = document.createElement('button');
        btn.textContent = `${listName} (${userShortlists[listName].length})`;
        btn.style.padding = '10px 15px';
        btn.style.textAlign = 'left';
        btn.style.background = listName === currentActiveList ? 'rgba(56, 189, 248, 0.2)' : 'rgba(255,255,255,0.05)';
        btn.style.color = listName === currentActiveList ? '#38bdf8' : 'white';
        btn.style.border = listName === currentActiveList ? '1px solid rgba(56, 189, 248, 0.5)' : '1px solid transparent';
        btn.style.borderRadius = '8px';
        btn.style.cursor = 'pointer';
        btn.style.fontWeight = listName === currentActiveList ? 'bold' : 'normal';
        
        btn.onclick = () => {
            currentActiveList = listName;
            renderSidebar();
            renderTable();
        };
        sidebar.appendChild(btn);
    }
    
    // Add Create List UI
    const createContainer = document.createElement('div');
    createContainer.style.marginTop = '20px';
    createContainer.style.borderTop = '1px solid var(--border-color)';
    createContainer.style.paddingTop = '15px';
    
    const input = document.createElement('input');
    input.type = 'text';
    input.placeholder = 'New list name...';
    input.id = 'new-list-input';
    input.style.width = '100%';
    input.style.padding = '8px';
    input.style.borderRadius = '6px';
    input.style.border = '1px solid var(--border-color)';
    input.style.background = 'rgba(255,255,255,0.05)';
    input.style.color = 'white';
    input.style.marginBottom = '10px';
    
    const createBtn = document.createElement('button');
    createBtn.textContent = 'Create List';
    createBtn.style.width = '100%';
    createBtn.style.padding = '8px';
    createBtn.style.borderRadius = '6px';
    createBtn.style.background = 'var(--accent-secondary)';
    createBtn.style.color = 'white';
    createBtn.style.border = 'none';
    createBtn.style.cursor = 'pointer';
    createBtn.style.fontWeight = 'bold';
    
    createBtn.onclick = async () => {
        const listName = input.value.trim();
        if (!listName) return alert('Enter a name for the list');
        
        try {
            const res = await fetch('/api/shortlist/create', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({list_name: listName})
            });
            if (res.ok) {
                // Refresh full data to get empty list
                const fetchRes = await fetch('/api/shortlist/my');
                const data = await fetchRes.json();
                userShortlists = data.shortlists || {};
                currentActiveList = listName;
                renderSidebar();
                renderTable();
            } else {
                const err = await res.json();
                alert(err.message || 'Failed to create shortlist');
            }
        } catch (e) {
            console.error(e);
            alert('Error creating list');
        }
    };
    
    createContainer.appendChild(input);
    createContainer.appendChild(createBtn);
    sidebar.appendChild(createContainer);
}

function renderTable() {
    const table = document.getElementById('shortlist-table');
    const tbody = document.getElementById('shortlist-body');
    const errorMsg = document.getElementById('error-msg');
    
    tbody.innerHTML = '';
    
    const list = userShortlists[currentActiveList] || [];
    
    if (list.length === 0) {
        table.style.display = 'none';
        errorMsg.style.display = 'block';
        errorMsg.style.color = 'var(--text-muted)';
        errorMsg.textContent = `You don't have any players in "${currentActiveList}" yet.`;
        return;
    }
    
    errorMsg.style.display = 'none';
    table.style.display = 'table';
    
    // Sort by added_at descending
    list.sort((a, b) => new Date(b.added_at) - new Date(a.added_at));
    
    list.forEach(p => {
        const tr = document.createElement('tr');
        const dateStr = p.added_at ? new Date(p.added_at).toLocaleDateString() : '-';
        
        tr.innerHTML = `
            <td>
                <a href="/report.html?id=${encodeURIComponent(p.wyscout_id)}&team=${encodeURIComponent(p.team)}&season=${encodeURIComponent(p.season)}" class="player-link" target="_blank">
                    ${p.name}
                </a>
            </td>
            <td>${p.team}</td>
            <td>${p.season}</td>
            <td>${p.position || '-'}</td>
            <td>${p.age || '-'}</td>
            <td>${dateStr}</td>
            <td>
                <button class="action-btn" onclick="removeFromShortlist('${p.wyscout_id}', '${p.team}', '${p.season}')">Remove</button>
            </td>
        `;
        
        tbody.appendChild(tr);
    });
}

window.removeFromShortlist = async function(wyscout_id, team, season) {
    if (!confirm('Are you sure you want to remove this player from this shortlist?')) return;
    
    try {
        const res = await fetch('/api/shortlist/remove', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ wyscout_id, team, season, list_name: currentActiveList })
        });
        
        if (res.ok) {
            // Optimistic update
            userShortlists[currentActiveList] = userShortlists[currentActiveList].filter(p => 
                !(String(p.wyscout_id) === String(wyscout_id) && p.team === team && p.season === season)
            );
            renderSidebar();
            renderTable();
        } else {
            alert('Failed to remove player');
        }
    } catch (e) {
        console.error(e);
        alert('Error communicating with server');
    }
};
