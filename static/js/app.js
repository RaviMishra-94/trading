// Global variables
let isAuthenticated = false;
let user = null;

// Helper function to load HTML content
async function loadContent(page) {
    const response = await fetch(`/get_content/${page}`);
    const content = await response.text();
    document.getElementById('content').innerHTML = content;
    initializePageFunctionality();
}

// Check authentication status
async function checkAuth() {
    try {
        const response = await fetch('/api/check-auth', { credentials: 'include' });
        const data = await response.json();
        if (data.authenticated) {
            isAuthenticated = true;
            user = data.user;
            loadContent('home');
        } else {
            window.location.href = '/login';
        }
    } catch (error) {
        console.error('Error:', error);
        window.location.href = '/login';
    }
}

// Initialize page-specific functionality
function initializePageFunctionality() {
    initializeInstrumentSearch();
    initializeMaxLossTargetTabs();
    initializeFormSubmission();
    initializeStrategyActions();  // New line added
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
                        const response = await fetch('https://ccxt.alphaquark-case.com/all-instruments', {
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
                maxLossInput.placeholder = maxLossPercentage.checked ? 'Enter percentage' : 'Enter MTM value';
            });
        });
    }

    if (targetPercentage && targetMTM && targetInput) {
        [targetPercentage, targetMTM].forEach(el => {
            el.addEventListener('change', () => {
                targetInput.placeholder = targetPercentage.checked ? 'Enter percentage' : 'Enter MTM value';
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
            const formData = new FormData(e.target);
            const rawData = Object.fromEntries(formData.entries());

            // Restructure the data
            const data = {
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

            console.log('Structured form data:', data);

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

                // Handle response (e.g., show a success message)
                if (response.ok) {
                    alert('Strategy started successfully!');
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
async function handleStrategyAction(action) {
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

    // Show confirmation dialog
    if (!confirm(confirmMessage)) {
        return; // If user cancels, do nothing
    }

    try {
        const response = await fetch(url, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
        });
        const result = await response.json();
        if (response.ok) {
            alert(`Action ${action} performed successfully`);
            // Optionally, update the UI here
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
    document.querySelectorAll('.close-l1').forEach(button => {
        button.addEventListener('click', () => handleStrategyAction('close-l1'));
    });
    document.querySelectorAll('.close-l2').forEach(button => {
        button.addEventListener('click', () => handleStrategyAction('close-l2'));
    });
    document.querySelectorAll('.close-position').forEach(button => {
        button.addEventListener('click', () => handleStrategyAction('close-position'));
    });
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

// Initialize the app
window.addEventListener('load', () => {
    checkAuth();
});