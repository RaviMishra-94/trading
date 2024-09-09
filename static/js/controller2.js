// controller2.js
alert("Controller2.js is loading!");
console.log('Controller2.js script started loading');
let controller2Strategies = {};

document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('controller2Form');
    const submitButton = document.getElementById('controller2Submit');
    const socket = io();

    initializeFormSubmission();
    initializeInstrumentSearch();
    initializeMaxLossTargetTabs();
    initializeStrategyActions();
    initializeSocket();

    function initializeFormSubmission() {
        if (submitButton) {
            submitButton.addEventListener('click', async (event) => {
                event.preventDefault();

                if (!validateForm()) return;

                const submissionData = prepareSubmissionData();
                await submitStrategy(submissionData);
            });
        }
    }

    function validateForm() {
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
        }
        return isValid;
    }

    function prepareSubmissionData() {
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

    async function submitStrategy(submissionData) {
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

    function initializeInstrumentSearch() {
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

    function initializeMaxLossTargetTabs() {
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

    function initializeStrategyActions() {
        const controller2Table = document.getElementById('controller2Table');
        if (controller2Table) {
            controller2Table.addEventListener('click', (e) => {
                if (e.target.classList.contains('close-position')) {
                    const strategyId = e.target.getAttribute('data-strategy-id');
                    handleStrategyAction('close-position', strategyId);
                }
            });
        }

        const killAllPositionsButton = document.getElementById('killAllPositionsController2');
        if (killAllPositionsButton) {
            killAllPositionsButton.addEventListener('click', async () => {
                if (confirm('Are you sure you want to close all Controller 2 positions?')) {
                    const strategyIds = Object.keys(controller2Strategies);
                    for (const strategyId of strategyIds) {
                        await handleStrategyAction('close-position', strategyId);
                    }
                    console.log('All Controller 2 positions closed');
                }
            });
        }
    }

    async function handleStrategyAction(action, strategyId) {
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

    function initializeSocket() {
        socket.on('strategy_update_controller2', function(data) {
            console.log('Controller 2 Strategy update received:', data);
            updateStrategyData(data);
        });
    }

    function updateStrategyData(data) {
        console.log('Updating Controller 2 strategy data:', data);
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
                <th>Status</th>
                <th>Instrument</th>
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
                <td>${status.leg_status}</td>
                <td>${status.leg_data.instrument}</td>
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
});