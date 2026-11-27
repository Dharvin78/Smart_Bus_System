/*! Revenue Trend Chart (Revenue by Month) */

const labels = JSON.parse(
    document.getElementById("chart-labels").textContent
);

const revenue = JSON.parse(
    document.getElementById("chart-data").textContent
);

const revenueCanvas = document.getElementById("revenueTrendChart");
const revenueContext = revenueCanvas.getContext("2d");
const revenueGradient = revenueContext.createLinearGradient(0, 0, 0, 340);
revenueGradient.addColorStop(0, "rgba(52, 120, 212, 0.30)");
revenueGradient.addColorStop(1, "rgba(52, 120, 212, 0.015)");
new Chart(revenueCanvas, {
    type: "line",
    data: {
        labels,
        datasets: [{
            label: "Revenue",
            data: revenue,
            borderColor: "#3478d4",
            backgroundColor: revenueGradient,
            borderWidth: 3,
            pointRadius: 3,
            pointHoverRadius: 6,
            pointBackgroundColor: "#fff",
            pointBorderWidth: 2,
            pointBorderColor: "#3478d4",
            fill: true,
            tension: 0.36
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { intersect: false, mode: "index" },
        scales: {
            y: { beginAtZero: true, grid: { color: "rgba(148,163,184,.16)" }, ticks: { callback: value => `RM ${Number(value).toLocaleString()}` } },
            x: { grid: { display: false } }
        },
        plugins: {
            legend: { display: false },
            tooltip: { callbacks: { label: context => `Revenue: RM ${Number(context.parsed.y).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` } }
        }
    }
});

/*! Booking Trend Chart (Bookings by Month) */

const bookingLabels = JSON.parse(
    document.getElementById("booking-labels").textContent
);

const bookingData = JSON.parse(
    document.getElementById("booking-data").textContent
);

new Chart(document.getElementById("bookingTrendChart"), {
    type: "line",
    data: {
        labels: bookingLabels,
        datasets: [{
            label: "Bookings",
            data: bookingData,
            borderColor: "#159b83",
            backgroundColor: "rgba(21, 155, 131, .13)",
            pointBackgroundColor: "#159b83",
            pointRadius: 4,
            pointHoverRadius: 6,
            borderWidth: 3,
            fill: true,
            tension: 0.32
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
            y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "rgba(148,163,184,.16)" } },
            x: { grid: { display: false } }
        },
        plugins: { legend: { display: false } }
    }
});

/* Driver Ratings */

const driverLabels = JSON.parse(
    document.getElementById("driver-labels").textContent
);

const driverRatingData = JSON.parse(
    document.getElementById("driver-rating-data").textContent
);

const driverRatingCounts = JSON.parse(
    document.getElementById("driver-rating-counts").textContent
);
new Chart(document.getElementById("driverRatingChart"), {
    type: "bar",
    data: {
        labels: driverLabels,
        datasets: [{
            label: "Average rating out of 5",
            data: driverRatingData,
            backgroundColor: "#f0a33a",
            borderRadius: 6,
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: "y",
        scales: { x: { min: 0, max: 5 } },
        plugins: {
            legend: { display: false },
            tooltip: { callbacks: {
                afterLabel: context => `${driverRatingCounts[context.dataIndex]} customer reviews`
            } }
        }
    }
});

/* Revenue by Customer*/
const customerLabels = JSON.parse(
    document.getElementById("customer-labels").textContent
);

const customerData = JSON.parse(
    document.getElementById("customer-data").textContent
);
const customerBookingCounts = JSON.parse(
    document.getElementById("customer-booking-counts").textContent
);

// Give every customer a readable row instead of clipping the chart to its
// default card height when the list contains more than a few names.
const customerChartCanvas = document.getElementById("customerChart");
customerChartCanvas.style.setProperty(
    "height",
    `${Math.max(320, customerLabels.length * 36)}px`,
    "important"
);

new Chart(customerChartCanvas, {
    type: "bar",
    data: {
        labels: customerLabels,
        datasets: [{
            label: "Paid spend (RM)",
            data: customerData,
            backgroundColor: ["#3478d4", "#19a78a", "#7a68cf", "#f0a33a", "#df6e7c", "#3ba6bd", "#7285a8", "#89a34b", "#d47d43", "#6095c2"],
            borderRadius: 7,
            borderSkipped: false,
            barThickness: 18
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: "y",
        plugins: {
            legend: { display: false },
            tooltip: { callbacks: {
                label: context => `RM ${Number(context.parsed.x).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`,
                afterLabel: context => `${customerBookingCounts[context.dataIndex]} paid booking(s)`
            } }
        },
        scales: { x: { beginAtZero: true, grid: { color: "rgba(148,163,184,.16)" }, ticks: { callback: value => `RM ${Number(value).toLocaleString()}` } }, y: { grid: { display: false } } }
    }
});

/* Popular Destinations Chart */

const destinationLabels = JSON.parse(
    document.getElementById("destination-labels").textContent
);

const destinationData = JSON.parse(
    document.getElementById("destination-data").textContent
);

new Chart(document.getElementById("destinationChart"), {
    type: "bar",
    data: {
        labels: destinationLabels,
        datasets: [{ label: "Bookings", data: destinationData, backgroundColor: ["#3478d4", "#19a78a", "#f0a33a"], borderRadius: 6 }]
    },
    options: {
        indexAxis: "y",
        responsive: true,
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true, ticks: { precision: 0 } } }
    }
});

/* Payment Methods Distribution */

const paymentLabels = JSON.parse(
    document.getElementById("payment-labels").textContent
);

const paymentData = JSON.parse(
    document.getElementById("payment-data").textContent
);

new Chart(document.getElementById("paymentChart"), {

    type: "doughnut",

    data: {

        labels: paymentLabels,

        datasets: [{
            data: paymentData,
            backgroundColor: ["#3478d4", "#19a78a", "#f0a33a", "#8b6bd6", "#e46f78", "#3ba6bd"],
            borderWidth: 3,
            borderColor: "#fff",
            hoverOffset: 8
        }]

    },

    options: {

        responsive: true,

        cutout: "58%",
        plugins: { legend: { position: "bottom", labels: { usePointStyle: true, padding: 18 } } }

    }

});

const maintenanceVehicleLabels = JSON.parse(
    document.getElementById("maintenance-vehicle-labels").textContent
);
const maintenanceTypeDatasets = JSON.parse(
    document.getElementById("maintenance-type-datasets").textContent
);
const maintenancePalette = ["#3478d4", "#19a78a", "#f0a33a", "#8b6bd6", "#e46f78", "#3ba6bd", "#8a9a45", "#6b7c93"];
new Chart(document.getElementById("maintenanceTypeChart"), {
    type: "bar",
    data: {
        labels: maintenanceVehicleLabels,
        datasets: maintenanceTypeDatasets.map((dataset, index) => ({
            ...dataset,
            backgroundColor: maintenancePalette[index % maintenancePalette.length],
            borderRadius: 5
        }))
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
            x: { stacked: true, grid: { display: false } },
            y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } }
        },
        plugins: { legend: { position: "bottom", labels: { usePointStyle: true, padding: 16 } } }
    }
});

const maintenanceCostData = JSON.parse(
    document.getElementById("maintenance-cost-data").textContent
);
new Chart(document.getElementById("maintenanceCostChart"), {
    type: "bar",
    data: {
        labels: maintenanceVehicleLabels,
        datasets: [{ label: "Maintenance cost (RM)", data: maintenanceCostData, backgroundColor: "#3478d4", borderRadius: 7 }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        indexAxis: "y",
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true, ticks: { callback: value => `RM ${value}` } } }
    }
});
