// Shared logic for Smart Competition Tags

async function initSmartCompetitionFilter(selectElementId) {
    try {
        const res = await fetch('/api/datascouting/metadata');
        if (!res.ok) throw new Error("API returned " + res.status);
        const data = await res.json();
        
        window.competitionIndex = data.competition_index || {};
        window.allCompetitions = data.competitions || [];
        
        const smartSelect = document.getElementById(selectElementId);
        if (!smartSelect) throw new Error("Element not found: " + selectElementId);
        
        // Extract unique categories
        let uniqueContinents = new Set();
        let uniqueCountries = new Set();
        let uniqueTiers = new Set();
        Object.values(window.competitionIndex).forEach(info => {
            if(info.continent && info.continent !== "Other") uniqueContinents.add(info.continent);
            if(info.country && info.country !== "Other") uniqueCountries.add(info.country);
            if(info.tier) uniqueTiers.add(info.tier);
        });
        
        const choicesData = [];
        
        // 1. Continents Group
        choicesData.push({
            label: 'Continents',
            id: 'grp-cont',
            choices: Array.from(uniqueContinents).sort().map(c => ({
                value: `Continent:${c}`,
                label: `[Continent] ${c}`
            }))
        });
        
        // 2. Countries Group
        choicesData.push({
            label: 'Countries',
            id: 'grp-coun',
            choices: Array.from(uniqueCountries).sort().map(c => ({
                value: `Country:${c}`,
                label: `[Country] ${c}`
            }))
        });

        // 3. Tiers Group
        choicesData.push({
            label: 'Tiers',
            id: 'grp-tier',
            choices: Array.from(uniqueTiers).sort().map(t => ({
                value: `Tier:${t}`,
                label: `[Tier] ${t}`
            }))
        });
        
        // 4. Leagues Group
        choicesData.push({
            label: 'Leagues',
            id: 'grp-leag',
            choices: window.allCompetitions.map(comp => ({
                value: `League:${comp}`,
                label: `[League] ${comp}`
            }))
        });
        
        // 5. Custom Filters
        choicesData.push({
            label: 'Custom Filters',
            id: 'grp-cust',
            choices: [
                { value: 'Custom:Big 5', label: '[Custom] Big 5' },
                { value: 'Custom:Next 14', label: '[Custom] Next 14' },
                { value: 'Custom:Big 5 Second Leagues', label: '[Custom] Big 5 Second Leagues' }
            ]
        });
        
        const choicesInstance = new Choices(smartSelect, {
            removeItemButton: true,
            searchEnabled: true,
            placeholderValue: 'Search Continent, Country, Tier or League...',
            itemSelectText: '',
            shouldSort: false
        });
        choicesInstance.setChoices(choicesData, 'value', 'label', true);
        
        return choicesInstance;
    } catch (err) {
        console.error("initSmartCompetitionFilter failed:", err);
        throw err;
    }
}

function resolveSmartCompetitions(selectedTags) {
    if (!selectedTags || selectedTags.length === 0) return [];
    
    const selectedContinents = selectedTags.filter(t => t.startsWith('Continent:')).map(t => t.replace('Continent:', ''));
    const selectedCountries = selectedTags.filter(t => t.startsWith('Country:')).map(t => t.replace('Country:', ''));
    const selectedTiers = selectedTags.filter(t => t.startsWith('Tier:')).map(t => t.replace('Tier:', ''));
    const explicitLeagues = selectedTags.filter(t => t.startsWith('League:')).map(t => t.replace('League:', ''));
    
    let customLeagues = [];
    if (selectedTags.includes('Custom:Big 5')) {
        customLeagues.push('Premier League', 'La Liga', 'Serie A', 'Bundesliga', 'Ligue 1');
    }
    if (selectedTags.includes('Custom:Big 5 Second Leagues')) {
        customLeagues.push('Championship', 'La Liga 2', 'Serie B', '2. Bundesliga', 'Ligue 2');
    }
    if (selectedTags.includes('Custom:Next 14')) {
        customLeagues.push('Eredivisie', 'Primeira Liga', 'Belgian Pro League', 'Super Lig', 'Süper Lig', 'Scottish Premiership', 'Czech Fortuna Liga', 'Swiss Super League', 'Austrian Bundesliga', 'Superliga', 'Eliteserien', "Ligat ha'Al", 'Greek Super League', 'Ukrainian Premier League', 'Serbian Super Liga');
    }
    
    const implicitLeagues = window.allCompetitions.filter(comp => {
        const info = window.competitionIndex[comp] || {};
        let passContinent = selectedContinents.length === 0 || selectedContinents.includes(info.continent);
        let passCountry = selectedCountries.length === 0 || selectedCountries.includes(info.country);
        let passTier = selectedTiers.length === 0 || selectedTiers.includes(info.tier);
        
        if (selectedContinents.length === 0 && selectedCountries.length === 0 && selectedTiers.length === 0) return false;
        return passContinent && passCountry && passTier;
    });
    
    return Array.from(new Set([...implicitLeagues, ...explicitLeagues, ...customLeagues]));
}
