async function loadInventory() {
    const container = document.getElementById("inventory-items");
    const steamId = new URLSearchParams(window.location.search).get("steam_id");

    if (!steamId) {
        container.innerHTML = "<p>Nie podano Steam ID.</p>";
        return;
    }

    try {
        const response = await fetch(`http://127.0.0.1:8000/inventory/${steamId}`);
        const data = await response.json();

        if (!data.assets || !data.descriptions) {
            container.innerHTML = "<p>Brak przedmiotów lub ekwipunek prywatny.</p>";
            return;
        }

        const descriptions = {};
        data.descriptions.forEach(desc => {
            descriptions[`${desc.classid}_${desc.instanceid}`] = desc;
        });

        container.innerHTML = "";
        data.assets.forEach(asset => {
            const desc = descriptions[`${asset.classid}_${asset.instanceid}`];
            if (!desc) return;

            const card = document.createElement("div");
            card.className = "item-card";
            card.innerHTML = `
                <img src="https://community.akamai.steamstatic.com/economy/image/${desc.icon_url}" 
                     alt="${desc.market_hash_name}" class="item-image">
                <h3>${desc.market_hash_name}</h3>
            `;
            container.appendChild(card);
        });
    } catch (error) {
        container.innerHTML = "<p>Błąd ładowania ekwipunku.</p>";
    }
}

loadInventory();