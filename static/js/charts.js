document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".flash-close").forEach((button) => {
        button.addEventListener("click", () => button.closest(".flash").remove());
    });

    if (typeof Chart === "undefined") return;

    const palette = ["#9a82d6", "#e7a5c0", "#f0bd91", "#8fc7b0", "#91b5dc", "#c5a5df", "#e6c77e", "#aaa6c9"];
    const readChartData = (canvas) => ({
        labels: JSON.parse(canvas.dataset.labels || "[]"),
        values: JSON.parse(canvas.dataset.values || "[]"),
    });
    const moneyTooltip = (context) => `₹${Number(context.parsed.y ?? context.parsed).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

    const monthlyCanvas = document.getElementById("monthlyChart");
    if (monthlyCanvas) {
        const data = readChartData(monthlyCanvas);
        new Chart(monthlyCanvas, {
            type: "bar",
            data: {
                labels: data.labels,
                datasets: [{
                    data: data.values,
                    backgroundColor: data.labels.map((_, index) => index === data.labels.length - 1 ? "#9a82d6" : "#dfd6f5"),
                    borderRadius: 8,
                    borderSkipped: false,
                    maxBarThickness: 42,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: { label: moneyTooltip }, displayColors: false },
                },
                scales: {
                    x: { grid: { display: false }, border: { display: false }, ticks: { color: "#9993a8", font: { family: "DM Sans" } } },
                    y: { beginAtZero: true, grid: { color: "#f1eef5" }, border: { display: false }, ticks: { color: "#aaa5b5", font: { family: "DM Sans" }, callback: (value) => `₹${Number(value).toLocaleString("en-IN")}` } },
                },
            },
        });
    }

    const categoryCanvas = document.getElementById("categoryChart");
    if (categoryCanvas) {
        const data = readChartData(categoryCanvas);
        new Chart(categoryCanvas, {
            type: "doughnut",
            data: {
                labels: data.labels,
                datasets: [{ data: data.values, backgroundColor: palette, borderColor: "#fff", borderWidth: 4, hoverOffset: 6 }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "70%",
                plugins: {
                    legend: { position: "bottom", labels: { usePointStyle: true, pointStyle: "circle", padding: 18, color: "#777184", font: { family: "DM Sans", size: 11 } } },
                    tooltip: { callbacks: { label: (context) => `${context.label}: ₹${Number(context.parsed).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` } },
                },
            },
        });
    }
});
