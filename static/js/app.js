// Global variables
let isAuthenticated = false;
let user = null;

// Helper function to load HTML content
async function loadContent(page) {
    const response = await fetch(`/get_content/${page}`);
    const content = await response.text();
    document.getElementById('content').innerHTML = content;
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
            // Redirect to login page if not authenticated
            window.location.href = '/login';
        }
    } catch (error) {
        console.error('Error:', error);
        // Redirect to login page if there's an error
        window.location.href = '/login';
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

// Controller form submission
document.addEventListener('submit', async (e) => {
    if (e.target.id === 'controllerForm') {
        e.preventDefault();
        const formData = new FormData(e.target);
        const data = Object.fromEntries(formData.entries());
        // Implement form submission logic here
        console.log('Form data:', data);
    }
});

// Instrument search
let debounceTimer;
document.addEventListener('input', async (e) => {
    if (e.target.id === 'instrument') {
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
                            li.addEventListener('click', () => {
                                e.target.value = option;
                                optionsList.classList.add('hidden');
                            });
                            optionsList.appendChild(li);
                        });
                        optionsList.classList.remove('hidden');
                    } else {
                        optionsList.classList.add('hidden');
                    }
                } catch (error) {
                    console.error('Error fetching instruments:', error);
                    optionsList.classList.add('hidden');
                }
            } else {
                optionsList.classList.add('hidden');
            }
        }, 300);
    }
});

// Close dropdown when clicking outside
document.addEventListener('click', (e) => {
    if (e.target.id !== 'instrument') {
        document.getElementById('instrumentOptions').classList.add('hidden');
    }
});

// Handle max loss and target tabs
document.addEventListener('click', (e) => {
    if (e.target.id === 'maxLossPercentage' || e.target.id === 'maxLossMTM') {
        document.getElementById('maxLossPercentage').classList.toggle('bg-blue-500');
        document.getElementById('maxLossPercentage').classList.toggle('text-white');
        document.getElementById('maxLossMTM').classList.toggle('bg-blue-500');
        document.getElementById('maxLossMTM').classList.toggle('text-white');
        document.getElementById('maxLoss').placeholder = e.target.id === 'maxLossPercentage' ? 'Enter percentage' : 'Enter MTM value';
    } else if (e.target.id === 'targetPercentage' || e.target.id === 'targetMTM') {
        document.getElementById('targetPercentage').classList.toggle('bg-blue-500');
        document.getElementById('targetPercentage').classList.toggle('text-white');
        document.getElementById('targetMTM').classList.toggle('bg-blue-500');
        document.getElementById('targetMTM').classList.toggle('text-white');
        document.getElementById('target').placeholder = e.target.id === 'targetPercentage' ? 'Enter percentage' : 'Enter MTM value';
    }
});

// Initialize the app
window.addEventListener('load', () => {
    checkAuth();
});