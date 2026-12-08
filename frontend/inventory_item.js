async function loadItemDetails() {
    const container = document.getElementById("item-details");
    const params = new URLSearchParams(window.location.search);
    const classid = params.get("classid");
    const instanceid = params.get("instanceid");

    if (!classid || !instanceid) {
        container.innerHTML = "<p>Nie podano identyfikatora przedmiotu.</p>";
        return;
    }

    try {
        const meResponse = await fetch("http://127.0.0.1:8000/me", {
            credentials: "include"
        });
        const me = await meResponse.json();

        if (!me.logged_in) {
            container.innerHTML = "<p>Nie jesteś zalogowany.</p>";
            return;
        }

        const response = await fetch(`http://127.0.0.1:8000/inventory/${me.steam_id}`);
        const data = await response.json();

        if (!data.descriptions) {
            container.innerHTML = "<p>Nie udało się pobrać danych.</p>";
            return;
        }

        const desc = data.descriptions.find(
            d => d.classid === classid && d.instanceid === instanceid
        );

        if (!desc) {
            container.innerHTML = "<p>Nie znaleziono przedmiotu.</p>";
            return;
        }

        // Pobieramy dodatkowe dane z bazy
        let extraData = { found: false };
        try {
            const dbResponse = await fetch(`http://127.0.0.1:8000/items/by-name?name=${encodeURIComponent(desc.market_hash_name)}`);
            extraData = await dbResponse.json();
        } catch (e) {
            extraData = { found: false };
        }

        container.innerHTML = `
            <div class="item-detail-card">
                <h1>${desc.market_hash_name}</h1>
                <img src="https://community.akamai.steamstatic.com/economy/image/${desc.icon_url}" 
                     alt="${desc.market_hash_name}" 
                     class="item-detail-image" 
                     loading="lazy"
                     onerror="this.src='https://via.placeholder.com/200x150?text=Brak+obrazka'">
                    <p class="rarity">${extraData.found ? (extraData.version || "—") : (desc.type || "—")}</p>
                    <p class="price">${extraData.found ? (extraData.min_price ?? "—") + " " + (extraData.currency || "PLN") : ""}</p>
                    ${extraData.found ? `
                    <p><strong>Sugerowana cena:</strong> ${extraData.suggested_price ?? "—"}</p>
                    <p><strong>Min. cena:</strong> ${extraData.min_price ?? "—"}</p>
                    <p><strong>Max. cena:</strong> ${extraData.max_price ?? "—"}</p>
                    <p><strong>Średnia cena:</strong> ${extraData.mean_price ?? "—"}</p>
                    <p><strong>Mediana:</strong> ${extraData.median_price ?? "—"}</p>
                    <p><strong>Ilość:</strong> ${extraData.quantity ?? "—"}</p>
                    <p><strong>Waluta:</strong> ${extraData.currency || "—"}</p>
                    ${extraData.item_page ? `<p><a href="${extraData.item_page}" target="_blank">Zobacz na Skinport</a></p>` : ""}
                    ${extraData.market_page ? `<p><a href="${extraData.market_page}" target="_blank">Strona marketu</a></p>` : ""}
                ` : "<p>Brak danych cenowych w bazie.</p>"}
            </div>
        `;
    } catch (error) {
        container.innerHTML = "<p>Błąd ładowania szczegółów.</p>";
    }
}

loadItemDetails();