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

        for (const asset of data.assets) {
            const desc = descriptions[`${asset.classid}_${asset.instanceid}`];
            if (!desc) continue;

            // Pobieramy dodatkowe dane z bazy
            let extraData = { found: false };
            try {
                const dbResponse = await fetch(`http://127.0.0.1:8000/items/by-name?name=${encodeURIComponent(desc.market_hash_name)}`);
                extraData = await dbResponse.json();
            } catch (e) {
                extraData = { found: false };
            }

            const card = document.createElement("div");
            card.className = "item-card";
            card.innerHTML = `
                <a href="inventory_item.html?classid=${asset.classid}&instanceid=${asset.instanceid}" class="card-link">
                    <img src="https://community.akamai.steamstatic.com/economy/image/${desc.icon_url}" alt="${desc.market_hash_name}" class="item-image" loading="lazy" onerror="this.src='https://via.placeholder.com/200x150?text=Brak+obrazka'">
                    <h3>${desc.market_hash_name}</h3>
                    <p class="rarity">${extraData.found ? (extraData.version || "—") : (desc.type || "—")}</p>
                    <p class="price">${extraData.found ? (extraData.min_price ?? "—") + " " + (extraData.currency || "PLN") : ""}</p>
                </a>
            `;
            container.appendChild(card);
        }
    } catch (error) {
        container.innerHTML = "<p>Błąd ładowania ekwipunku.</p>";
    }
}

loadInventory();