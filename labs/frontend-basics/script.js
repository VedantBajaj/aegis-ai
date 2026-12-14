
const API_URL = "http://127.0.0.1:8000/api/orders/summary";

const ordersElement = document.getElementById("total-orders");
const revenueElement = document.getElementById("total-revenue");
const sourceElement = document.getElementById("data-source");
const statusElement = document.getElementById("status-message");
const refreshButton = document.getElementById("refresh-button");

let hasLoadedData = false;

async function refreshOrders() {

    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";
    statusElement.textContent = "Retrieving order summary...";

    try {

        const response = await fetch(API_URL);

        if (!response.ok) {
            throw new Error(`HTTP error: ${response.status}`);
        }

        const data = await response.json();

        ordersElement.textContent =
            `Total Orders: ${data.total_orders}`;

        revenueElement.textContent =
            `Total Revenue: ${data.currency} ${data.total_revenue.toFixed(2)}`;

        sourceElement.textContent =
            `Data Source: ${data.source} (via FastAPI)`;

        hasLoadedData = true;

        statusElement.textContent = "Data loaded successfully";

        console.log("Received backend data:", data);

    } catch (error) {

        statusElement.textContent = hasLoadedData
            ? "Unable to refresh. Showing last successful values."
            : "Unable to retrieve data from backend.";

        console.error("API request failed:", error);

    } finally {

        refreshButton.disabled = false;
        refreshButton.textContent = "Refresh Orders";

    }
}

refreshButton.addEventListener("click", refreshOrders);
