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

        container.innerHTML = `
        <div class="item-detail-card">
            <h1>${desc.market_hash_name}</h1>
            <img src="https://community.akamai.steamstatic.com/economy/image/${desc.icon_url}" alt="${desc.market_hash_name}" class="item-detail-image" loading="lazy" onerror="this.src='https://via.placeholder.com/200x150?text=Brak+obrazka'">
            <p class="rarity">${desc.type || "—"}</p>
            <p><strong>Nazwa:</strong> ${desc.name || "—"}</p>
            <p><strong>Market Hash Name:</strong> ${desc.market_hash_name || "—"}</p>
            <p><strong>Tradable:</strong> ${desc.tradable ? "Tak" : "Nie"}</p>
            <p><strong>Marketable:</strong> ${desc.marketable ? "Tak" : "Nie"}</p>
            <p><strong>Commodity:</strong> ${desc.commodity ? "Tak" : "Nie"}</p>
            ${desc.market_tradable_restriction ? `<p><strong>Ograniczenie handlu:</strong> ${desc.market_tradable_restriction} dni</p>` : ""}
        </div>
`;
    } catch (error) {
        container.innerHTML = "<p>Błąd ładowania szczegółów.</p>";
    }
}

loadItemDetails();