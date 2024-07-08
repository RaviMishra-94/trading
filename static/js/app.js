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
}

// Initialize instrument search
function initializeInstrumentSearch() {
    const instrumentInput = document.getElementById('instrument');
    if (!instrumentInput) return;

    let debounceTimer;
    instrumentInput.addEventListener('input', async (e) => {
        const optionsList = document.getElementById('instrumentOptions');
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(async () => {
            const input = e.target.value;
            if (input.length >= 3) {
                try {
                    const response = await fetch('https://ccxt.alphaquark-case.com/symbol', {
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
        if (e.target.id !== 'instrument') {
            const optionsList = document.getElementById('instrumentOptions');
            if (optionsList) {
                optionsList.classList.add('d-none');
            }
        }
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
            const data = Object.fromEntries(formData.entries());
            console.log('Form data:', data);
            // Here you would typically send the data to your server
            // await fetch('/submit-form', { method: 'POST', body: JSON.stringify(data) });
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

// Initialize the app
window.addEventListener('load', () => {
    checkAuth();
});