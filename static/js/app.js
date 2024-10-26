// app.js
// Global variables
let isAuthenticated = false;
let user = null;
let socket = null;
let strategies = {};
let strategyChart = null;
let pnlData = null;
let controller2Strategies = {};

// Function to initialize the bar chart
function initializeBarChart() {
    const ctx = document.getElementById('strategyChart');
    if (!ctx) return;

    strategyChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: [],
            datasets: [{
                label: 'Realized PNL',
                data: [],
                backgroundColor: [],
                borderColor: [],
                borderWidth: 1
            }]
        },
        options: {
            scales: {
                y: {
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: 'Realized PNL'
                    }
                }
            },
            responsive: true,
            plugins: {
                title: {
                    display: true,
                    text: 'Strategy PNL Performance'
                }
            }
        }
    });
}

async function fetchPNLData() {
    try {
        const response = await fetch('/api/pnl-data');
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        pnlData = await response.json();
        return pnlData;
    } catch (error) {
        console.error('Error fetching PNL data:', error);
        return null;
    }
}

async function initializePNLData() {
    if (!pnlData) {
        pnlData = await fetchPNLData();
        if (!pnlData) return;
    }

    // Extract unique dates
    const availableDates = [...new Set(pnlData.map(item => {
        const date = new Date(item.strategy_date);
        return date.toISOString().split('T')[0];
    }))];

    // Sort dates in descending order
    availableDates.sort((a, b) => new Date(b) - new Date(a));

    // Populate the date dropdown
    const dateSelect = document.getElementById('dateSelect');
    if (!dateSelect) return;

    // Clone and replace the select element to remove old event listeners
    const newDateSelect = dateSelect.cloneNode(true);
    dateSelect.parentNode.replaceChild(newDateSelect, dateSelect);

    newDateSelect.innerHTML = '<option value="">Select Date</option>';
    availableDates.forEach(date => {
        const option = document.createElement('option');
        option.value = date;
        option.textContent = date;
        newDateSelect.appendChild(option);
    });

    // Add event listener to the new date select
    newDateSelect.addEventListener('change', function() {
        if (this.value) {
            updateBarChart(this.value);
        }
    });

    // Update the chart with the first available date
    if (availableDates.length > 0) {
        newDateSelect.value = availableDates[0];
        updateBarChart(availableDates[0]);
    }
}

function updateBarChart(selectedDate) {
    if (!strategyChart || !pnlData) {
        console.error('Chart or PNL data not initialized');
        return;
    }

    // Filter data for the selected date
    const filteredData = pnlData.filter(item => {
        const itemDate = new Date(item.strategy_date);
        return itemDate.toISOString().split('T')[0] === selectedDate;
    });

    // Process the data
    const labels = filteredData.map(item => item.strategy_id);
    const data = filteredData.map(item => item.realized_pnl);
    const backgroundColors = data.map(value => value >= 0 ? 'rgba(75, 192, 192, 0.6)' : 'rgba(255, 99, 132, 0.6)');
    const borderColors = data.map(value => value >= 0 ? 'rgba(75, 192, 192, 1)' : 'rgba(255, 99, 132, 1)');

    // Update chart data
    strategyChart.data.labels = labels;
    strategyChart.data.datasets[0].data = data;
    strategyChart.data.datasets[0].backgroundColor = backgroundColors;
    strategyChart.data.datasets[0].borderColor = borderColors;

    // Update chart title
    strategyChart.options.plugins.title.text = `Strategy PNL Performance for ${selectedDate}`;

    // Refresh the chart
    strategyChart.update();
}

// Helper function to load HTML content
async function loadContent(page) {
    try {
        const response = await fetch(`/get_content/${page}`);
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }
        const content = await response.text();
        document.getElementById('content').innerHTML = content;
        updatePageTitle(page);
        initializePageFunctionality();
    } catch (error) {
        console.error("Error loading content:", error);
    }
}

function updatePageTitle(page) {
    let title = 'Jainam Legs';
    switch(page) {
        case 'home':
            title = 'Home - ' + title;
            break;
        case 'barchart':
            title = 'PnL Chart - ' + title;
            break;
        case 'profile':
            title = 'User Profile - ' + title;
            break;
        // Add more cases for other pages
        default:
            title = page.charAt(0).toUpperCase() + page.slice(1) + ' - ' + title;
    }
    document.title = title;
}

// Check authentication status
async function checkAuth() {
    try {
        const response = await fetch('/api/check-auth', { credentials: 'include' });
        const data = await response.json();
        if (data.authenticated) {
            isAuthenticated = true;
            user = data.user;
            await loadContent('home');
        } else {
            window.location.href = '/login';
        }
    } catch (error) {
        console.error('Error:', error);
        window.location.href = '/login';
    }
}

// Initialize socket connection
function initializeSocket() {
    socket = io({
        auth: {
            token: currentUserEmail
        }
    });

    socket.on('connect', () => {
        console.log('Connected to server');
    });

    socket.on('strategy_update', (data) => {
//        console.log('Received strategy update:', data);
        updateStrategyData(data);
    });

    socket.on('strategy_update_controller2', (data) => {
//        console.log('Received Controller 2 strategy update:', data);
        updateController2StrategyData(data);
    });

    socket.on('disconnect', () => {
        console.log('Disconnected from server');
    });

    socket.on('error', (error) => {
        console.error('Socket.IO Error:', error);
    });
}

function updateStrategyData(data) {
//    console.log('Updating strategy data:', data);
    const { strategy_id, status } = data;
    strategies[strategy_id] = status;
    updateStrategiesTable();
    updateBarChart();
}

// Function to create and update the strategies table
function updateStrategiesTable() {
    console.log('Updating strategies table');
    const table = document.getElementById('strategiesTable');
    if (!table) return;

    table.innerHTML = '';
    const thead = document.createElement('thead');
    thead.innerHTML = `
        <tr>
            <th class="text-center">Sr.</th>
            <th>Leg1 Status</th>
            <th>Leg1 Instrument</th>
            <th>Leg1 QTY</th>
            <th>Leg1 Entry Price</th>
            <th>Leg2 Status</th>
            <th>Leg2 Instrument</th>
            <th>Leg2 QTY</th>
            <th>Leg2 Entry Price</th>
            <th>Max Loss</th>
            <th>Target</th>
            <th>Total PNL</th>
            <th>Adjustments</th>
            <th>Actions</th>
        </tr>
    `;
    table.appendChild(thead);

    const tbody = document.createElement('tbody');
    Object.entries(strategies).forEach(([strategyId, status], index) => {
        const row = document.createElement('tr');
        row.setAttribute('data-strategy-id', strategyId);
        row.innerHTML = `
            <td class="text-center">${index + 1}</td>
            <td>${status.leg1_status}</td>
            <td>${status.leg1_data.instrument}</td>
            <td class="text-center">${status.leg1_data.quantity}</td>
            <td class="text-center">${status.entryPriceL1}</td>
            <td>${status.leg2_status}</td>
            <td>${status.leg2_data.instrument}</td>
            <td class="text-center">${status.leg2_data.quantity}</td>
            <td class="text-center">${status.entryPriceL2}</td>
            <td class="text-center">${status.order_data.maxLoss.value} ${status.order_data.maxLoss.type}</td>
            <td class="text-center">${status.order_data.target.value} ${status.order_data.target.type}</td>
            <td class="text-center">${status.total_pnl.toFixed(2)}</td>
            <td class="text-center">${status.adjustment_count}</td>
            <td>
                <button class="btn btn-danger btn-sm close-position" data-strategy-id="${strategyId}">Close Positions</button>
            </td>
        `;
        tbody.appendChild(row);
    });
    table.appendChild(tbody);
}

// Initialize page-specific functionality
function initializePageFunctionality() {
    initializeInstrumentSearch();
    initializeMaxLossTargetTabs();
    initializeFormSubmission();
    initializeStrategyActions();
    updateStrategiesTable();  // Initial table creation
    initializeController2();
    if (document.getElementById('strategyChart')) {
        initializeBarChart();
        initializePNLData();
    }
}

// Initialize instrument search
function initializeInstrumentSearch() {
    const instrumentInputs = [document.getElementById('instrument1'), document.getElementById('instrument2')];
    instrumentInputs.forEach((instrumentInput, index) => {
        if (!instrumentInput) return;

        let debounceTimer;
        instrumentInput.addEventListener('input', async (e) => {
            const optionsList = document.getElementById(`instrumentOptions${index + 1}`);
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(async () => {
                const input = e.target.value;
                if (input.length >= 3) {
                    try {
                        const response = await fetch('http://127.0.0.1:5000/all-instruments', {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json',
                            },
                            body: JSON.stringify({ symbols: [input] }),
                        });
                        const data = await response.json();
                        if (data.status === 0 && data.match) {
                            optionsList.innerHTML = '';
                            data.match.forEach(option => {
                                const li = document.createElement('li');
                                li.textContent = option;
                                li.className = 'list-group-item';
                                li.addEventListener('click', () => {
                                    e.target.value = option;
                                    optionsList.classList.add('d-none');
                                });
                                optionsList.appendChild(li);
                            });
                            optionsList.classList.remove('d-none');
                        } else {
                            optionsList.classList.add('d-none');
                        }
                    } catch (error) {
                        console.error('Error fetching instruments:', error);
                        optionsList.classList.add('d-none');
                    }
                } else {
                    optionsList.classList.add('d-none');
                }
            }, 300);
        });

        // Close dropdown when clicking outside
        document.addEventListener('click', (e) => {
            if (e.target.id !== `instrument${index + 1}`) {
                const optionsList = document.getElementById(`instrumentOptions${index + 1}`);
                if (optionsList) {
                    optionsList.classList.add('d-none');
                }
            }
        });
    });
}

// Initialize max loss and target tabs
function initializeMaxLossTargetTabs() {
    const maxLossPercentage = document.getElementById('maxLossPercentage');
    const maxLossMTM = document.getElementById('maxLossMTM');
    const targetPercentage = document.getElementById('targetPercentage');
    const targetMTM = document.getElementById('targetMTM');
    const maxLossInput = document.getElementById('maxLoss');
    const targetInput = document.getElementById('target');

    if (maxLossPercentage && maxLossMTM && maxLossInput) {
        [maxLossPercentage, maxLossMTM].forEach(el => {
            el.addEventListener('change', () => {
                maxLossInput.placeholder = maxLossMTM.checked ? 'Enter MTM value' : 'Enter percentage';
            });
        });
    }

    if (targetPercentage && targetMTM && targetInput) {
        [targetPercentage, targetMTM].forEach(el => {
            el.addEventListener('change', () => {
                targetInput.placeholder = targetMTM.checked ? 'Enter MTM value' : 'Enter percentage';
            });
        });
    }
}
// Initialize form submission
function initializeFormSubmission() {
    const form = document.getElementById('controllerForm');
    if (form) {
        form.addEventListener('submit', async (e) => {
            e.preventDefault();

            // Perform client-side validation
            let isValid = true;
            form.querySelectorAll('input, select').forEach((element) => {
                if (element.hasAttribute('required') && !element.value) {
                    element.classList.add('is-invalid');
                    isValid = false;
                } else {
                    element.classList.remove('is-invalid');
                }
            });

            if (!isValid) {
                alert('Please fill all the required fields.');
                return;
            }

            const formData = new FormData(e.target);
            const rawData = Object.fromEntries(formData.entries());

            ['entryTime', 'exitTime'].forEach((field) => {
                if (rawData[field] && rawData[field].length === 16) {  // length check ensures the format is 'YYYY-MM-DDTHH:MM'
                    rawData[field] += ':00';
                }
            });

            // Restructure the data
            const data = {
                useremail: currentUserEmail,
                entryTime: rawData.entryTime,
                leg1: {
                    instrument: rawData.instrument1,
                    orderType: rawData.orderType1,
                    orderType2: rawData.orderType21,
                    lots: rawData.lots1
                },
                leg2: {
                    instrument: rawData.instrument2,
                    orderType: rawData.orderType2,
                    orderType2: rawData.orderType22,
                    lots: rawData.lots2
                },
                adjustment: rawData.adjustment,
                adjustmentCycle: rawData.adjustmentCycle,
                maxLoss: {
                    type: document.querySelector('[name="maxLossType"]:checked').id.replace('maxLoss', ''),
                    value: rawData.maxLoss
                },
                target: {
                    type: document.querySelector('[name="targetType"]:checked').id.replace('target', ''),
                    value: rawData.target
                },
                exitTime: rawData.exitTime
            };

//            console.log('Structured form data:', data);

            try {
                const response = await fetch('/jainam/start-strategy', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify(data),
                });
                const result = await response.json();
                console.log('Server response:', result);

                if (response.ok) {
                    alert(`Strategy started successfully! Strategy ID: ${result.strategy_id}`);
                } else {
                    alert('Failed to start strategy: ' + result.message);
                }
            } catch (error) {
                console.error('Error submitting form:', error);
                alert('An error occurred. Please try again.');
            }
        });
    }
}

// function to handle strategy actions
async function handleStrategyAction(action, strategyId) {
    let url;
    let confirmMessage;
    switch (action) {
        case 'close-l1':
            url = '/jainam/close-l1';
            confirmMessage = 'Are you sure you want to close Leg 1?';
            break;
        case 'close-l2':
            url = '/jainam/close-l2';
            confirmMessage = 'Are you sure you want to close Leg 2?';
            break;
        case 'close-position':
            url = '/jainam/stop-strategy';
            confirmMessage = 'Are you sure you want to close the entire position?';
            break;
        default:
            console.error('Unknown action:', action);
            return;
    }

    console.log(`Attempting ${action} for strategy ${strategyId}`);

    if (!confirm(confirmMessage)) {
        console.log('Action cancelled by user');
        return;
    }

    try {
        console.log(`Sending request to ${url}`);
        const response = await fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ strategy_id: strategyId }),
        });
        const result = await response.json();
        console.log('Server response:', result);

        if (response.ok) {
            alert(`Action ${action} performed successfully for strategy ${strategyId}`);
            if (action === 'close-position') {
                delete strategies[strategyId];
                updateStrategiesTable();
            }
        } else {
            alert('Failed to perform action: ' + result.message);
        }
    } catch (error) {
        console.error('Error performing action:', error);
        alert('An error occurred. Please try again.');
    }
}

// function to set up event listeners for strategy action buttons
function initializeStrategyActions() {
    const strategiesTable = document.getElementById('strategiesTable');
    if (strategiesTable) {
        strategiesTable.addEventListener('click', (e) => {
            const target = e.target;
            if (target.tagName === 'BUTTON') {
                let action;
                if (target.classList.contains('close-l1')) {
                    action = 'close-l1';
                } else if (target.classList.contains('close-l2')) {
                    action = 'close-l2';
                } else if (target.classList.contains('close-position')) {
                    action = 'close-position';
                }

                if (action) {
                    const strategyId = target.getAttribute('data-strategy-id');
                    console.log(`Action ${action} triggered for strategy ${strategyId}`);
                    handleStrategyAction(action, strategyId);
                }
            }
        });
    } else {
        console.error('strategiesTable element not found');
    }

    const killAllPositionsButton = document.getElementById('killAllPositions');
    if (killAllPositionsButton) {
        killAllPositionsButton.addEventListener('click', async () => {
            if (confirm('Are you sure you want to close all positions?')) {
                const strategyIds = Object.keys(strategies);
                for (const strategyId of strategyIds) {
                    await handleStrategyAction('close-position', strategyId);
                }
                console.log('All positions closed');
            }
        });
    }
}

// Event listener for navigation and logout
document.addEventListener('click', async (e) => {
    if (e.target.matches('[data-page]')) {
        e.preventDefault();
        const page = e.target.getAttribute('data-page');
        loadContent(page);
    } else if (e.target.matches('a[href="/logout"]')) {
        e.preventDefault();
        try {
            const response = await fetch('/logout', { method: 'GET' });
            if (response.ok) {
                window.location.href = '/login';
            } else {
                console.error('Logout failed');
            }
        } catch (error) {
            console.error('Error during logout:', error);
        }
    }
});

// controller2 js

function initializeController2() {
    initializeController2FormSubmission();
    initializeController2InstrumentSearch();
    initializeController2MaxLossTargetTabs();
    initializeController2StrategyActions();
    updateController2Table();
}

function initializeController2FormSubmission() {
    const form = document.getElementById('controller2Form');
    const submitButton = document.getElementById('controller2Submit');
    if (submitButton) {
        submitButton.addEventListener('click', async (event) => {
            event.preventDefault();

            if (!validateController2Form()) return;

            const submissionData = prepareController2SubmissionData();
            await submitController2Strategy(submissionData);
        });
    }
}

function validateController2Form() {
    let isValid = true;
    const form = document.getElementById('controller2Form');
    form.querySelectorAll('input, select').forEach((element) => {
        if (element.value.trim() === '') {
            element.classList.add('is-invalid');
            isValid = false;
        } else {
            element.classList.remove('is-invalid');
        }
    });

    // Check radio buttons for maxLoss and target
    if (!form.querySelector('input[name="controller2-maxLossType"]:checked')) {
        isValid = false;
        form.querySelectorAll('input[name="controller2-maxLossType"]').forEach(el => el.classList.add('is-invalid'));
    }
    if (!form.querySelector('input[name="controller2-targetType"]:checked')) {
        isValid = false;
        form.querySelectorAll('input[name="controller2-targetType"]').forEach(el => el.classList.add('is-invalid'));
    }

    if (!isValid) {
        alert('Please fill all the fields.');
    }
    return isValid;
}


function prepareController2SubmissionData() {
    const form = document.getElementById('controller2Form');
    const formData = new FormData(form);
    const rawData = Object.fromEntries(formData.entries());

    ['entryTime', 'exitTime'].forEach((field) => {
        if (rawData[field] && rawData[field].length === 16) {
            rawData[field] += ':00';
        }
    });

    return {
        useremail: currentUserEmail,
        entryTime: rawData.entryTime,
        exitTime: rawData.exitTime,
        maxLoss: {
            type: document.querySelector('[name="controller2-maxLossType"]:checked').id.replace('controller2-maxLoss', ''),
            value: rawData.maxLoss
        },
        target: {
            type: document.querySelector('[name="controller2-targetType"]:checked').id.replace('controller2-target', ''),
            value: rawData.target
        },
        leg: {
            instrument: rawData.instrument,
            transactionType: rawData.transactionType,
            orderType: rawData.orderType,
            orderType2: rawData.orderType2,
            lots: rawData.lots
        }
    };
}

async function submitController2Strategy(submissionData) {
    try {
        const response = await fetch('/jainam/start-controller2', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(submissionData),
        });
        const result = await response.json();
        console.log('Server response:', result);

        if (response.ok) {
            alert(`Strategy started successfully! Strategy ID: ${result.strategy_id}`);
        } else {
            alert('Failed to start strategy: ' + result.message);
        }
    } catch (error) {
        console.error('Error:', error);
        alert('An error occurred while starting the strategy.');
    }
}

function initializeController2InstrumentSearch() {
    const instrumentInput = document.getElementById('controller2-instrument');
    if (!instrumentInput) return;

    let debounceTimer;
    instrumentInput.addEventListener('input', async (e) => {
        const optionsList = document.getElementById('controller2-instrumentOptions');
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(async () => {
            const input = e.target.value;
            if (input.length >= 3) {
                try {
                    const response = await fetch('/all-instruments', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({symbols: [input]}),
                    });
                    const data = await response.json();
                    if (data.status === 0 && data.match) {
                        optionsList.innerHTML = '';
                        data.match.forEach(item => {
                            const li = document.createElement('li');
                            li.textContent = item;
                            li.classList.add('list-group-item');
                            li.addEventListener('click', function() {
                                instrumentInput.value = this.textContent;
                                optionsList.classList.add('d-none');
                            });
                            optionsList.appendChild(li);
                        });
                        optionsList.classList.remove('d-none');
                    } else {
                        optionsList.classList.add('d-none');
                    }
                } catch (error) {
                    console.error('Error:', error);
                    optionsList.classList.add('d-none');
                }
            } else {
                optionsList.classList.add('d-none');
            }
        }, 300);
    });

    document.addEventListener('click', function(event) {
        if (!instrumentInput.contains(event.target) && !document.getElementById('controller2-instrumentOptions').contains(event.target)) {
            document.getElementById('controller2-instrumentOptions').classList.add('d-none');
        }
    });
}

function initializeController2MaxLossTargetTabs() {
    const maxLossPercentage = document.getElementById('controller2-maxLossPercentage');
    const maxLossMTM = document.getElementById('controller2-maxLossMTM');
    const targetPercentage = document.getElementById('controller2-targetPercentage');
    const targetMTM = document.getElementById('controller2-targetMTM');
    const maxLossInput = document.getElementById('controller2-maxLoss');
    const targetInput = document.getElementById('controller2-target');

    if (maxLossPercentage && maxLossMTM && maxLossInput) {
        [maxLossPercentage, maxLossMTM].forEach(el => {
            el.addEventListener('change', () => {
                maxLossInput.placeholder = maxLossMTM.checked ? 'Enter MTM value' : 'Enter percentage';
            });
        });
    }

    if (targetPercentage && targetMTM && targetInput) {
        [targetPercentage, targetMTM].forEach(el => {
            el.addEventListener('change', () => {
                targetInput.placeholder = targetMTM.checked ? 'Enter MTM value' : 'Enter percentage';
            });
        });
    }
}

function initializeController2StrategyActions() {
    const controller2Table = document.getElementById('controller2Table');
    if (controller2Table) {
        controller2Table.addEventListener('click', (e) => {
            if (e.target.classList.contains('close-position')) {
                const strategyId = e.target.getAttribute('data-strategy-id');
                handleController2StrategyAction('close-position', strategyId);
            }
        });
    }

    const killAllPositionsButton = document.getElementById('killAllPositionsController2');
    if (killAllPositionsButton) {
        killAllPositionsButton.addEventListener('click', async () => {
            if (confirm('Are you sure you want to close all Controller 2 positions?')) {
                const strategyIds = Object.keys(controller2Strategies);
                for (const strategyId of strategyIds) {
                    await handleController2StrategyAction('close-position', strategyId);
                }
                console.log('All Controller 2 positions closed');
            }
        });
    }
}

async function handleController2StrategyAction(action, strategyId) {
    if (action !== 'close-position') {
        console.error('Unknown action:', action);
        return;
    }

    if (!confirm('Are you sure you want to close this position?')) {
        console.log('Action cancelled by user');
        return;
    }

    try {
        const response = await fetch('/jainam/stop-controller2', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify({ strategy_id: strategyId }),
        });
        const result = await response.json();
        console.log('Server response:', result);

        if (response.ok) {
            alert(`Position closed successfully for strategy ${strategyId}`);
            delete controller2Strategies[strategyId];
            updateController2Table();
        } else {
            alert('Failed to close position: ' + result.message);
        }
    } catch (error) {
        console.error('Error closing position:', error);
        alert('An error occurred. Please try again.');
    }
}

function updateController2StrategyData(data) {
//    console.log('Updating Controller 2 strategy data:', data);
    const { strategy_id, status } = data;
    controller2Strategies[strategy_id] = status;
    updateController2Table();
}

function updateController2Table() {
    console.log('Updating Controller 2 strategies table');
    const table = document.getElementById('controller2Table');
    if (!table) return;

    table.innerHTML = '';
    const thead = document.createElement('thead');
    thead.innerHTML = `
        <tr>
            <th class="text-center">Sr.</th>
            <th>Instrument</th>
            <th>Buy/Sell</th>
            <th>QTY</th>
            <th>Entry Price</th>
            <th>Max Loss</th>
            <th>Target</th>
            <th>Total PNL</th>
            <th>Actions</th>
        </tr>
    `;
    table.appendChild(thead);

    const tbody = document.createElement('tbody');
    Object.entries(controller2Strategies).forEach(([strategyId, status], index) => {
        const row = document.createElement('tr');
        row.setAttribute('data-strategy-id', strategyId);
        row.innerHTML = `
            <td class="text-center">${index + 1}</td>
            <td>${status.leg_data.instrument}</td>
            <td class="text-center">${status.leg_data.transactionType}</td>
            <td class="text-center">${status.leg_data.quantity}</td>
            <td class="text-center">${status.entryPrice}</td>
            <td class="text-center">${status.order_data.maxLoss.value} ${status.order_data.maxLoss.type}</td>
            <td class="text-center">${status.order_data.target.value} ${status.order_data.target.type}</td>
            <td class="text-center">${status.total_pnl.toFixed(2)}</td>
            <td>
                <button class="btn btn-danger btn-sm close-position" data-strategy-id="${strategyId}">Close Position</button>
            </td>
        `;
        tbody.appendChild(row);
    });
    table.appendChild(tbody);
}

// Initialize the app
window.addEventListener('load', () => {
    checkAuth();
    initializeSocket();
});