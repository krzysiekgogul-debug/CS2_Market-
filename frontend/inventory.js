async function loadInventory() {
    const container = document.getElementById("inventory-items");

    try {
        const meResponse = await fetch("http://127.0.0.1:8000/me", {
            credentials: "include"
        });
        const me = await meResponse.json();

        if (!me.logged_in) {
            container.innerHTML = `<p>Nie jesteś zalogowany. <a href="http://127.0.0.1:8000/login">Zaloguj się przez Steam</a></p>`;
            return;
        }

        const steamId = me.steam_id;

        const response = await fetch(`http://127.0.0.1:8000/inventory/${steamId}`);
        const data = await response.json();

        if (!data.assets || !data.descriptions) {
            container.innerHTML = "<p>Brak przedmiotów lub twój ekwipunek jest prywatny.</p>";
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
                <a href="inventory-item.html?classid=${asset.classid}&instanceid=${asset.instanceid}" class="card-link">
                    <img src="https://community.akamai.steamstatic.com/economy/image/${desc.icon_url}" alt="${desc.market_hash_name}" class="item-image" loading="lazy" onerror="this.src='https://via.placeholder.com/200x150?text=Brak+obrazka'">
                    <h3>${desc.market_hash_name}</h3>
                    <p class="rarity">${desc.type || "—"}</p>
                </a>
            `;
container.appendChild(card);
        });
    } catch (error) {
        container.innerHTML = "<p>Błąd ładowania ekwipunku.</p>";
    }
}

loadInventory();