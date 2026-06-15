/**
 * GesByMoulz - Core JS Utilities
 * Handling: API calls, modern notifications, and global error management.
 */

// 1. RE-DEFINING NOTIFICATIONS (Simplified & Modern)
// Already defined in base.html for flash messages, but let's make it robust here too.
function showNotification(message, type = 'success') {
    const container = document.getElementById('toast-container');
    if (!container) return; // Silent fail if layout not ready

    const toast = document.createElement('div');
    toast.className = `custom-toast toast-${type}`;
    
    // Choose icon based on type
    let icon = 'fa-info-circle text-primary';
    if(type === 'success') icon = 'fa-check-circle text-success';
    if(type === 'error') icon = 'fa-exclamation-triangle text-danger';
    if(type === 'warning') icon = 'fa-exclamation-circle text-warning';

    toast.innerHTML = `
        <i class="fas ${icon} fa-lg"></i>
        <div class="flex-grow-1" style="font-weight: 500;">${message}</div>
        <i class="fas fa-times text-muted" style="cursor:pointer; padding: 5px;" onclick="this.parentElement.remove()"></i>
    `;
    
    container.appendChild(toast);
    
    // Success: Auto-dismiss after 2 seconds (as requested)
    if (type === 'success') {
        setTimeout(() => {
            if(toast.parentElement) {
                toast.style.animation = 'fadeOut 0.5s ease forwards';
                setTimeout(() => toast.remove(), 500);
            }
        }, 2000);
    }
    // Errors/Warnings remain until manual click
}

// 2. GLOBAL FETCH WRAPPER (Error management)
window.apiRequest = async function(url, options = {}) {
    const defaultHeaders = {
        'Content-Type': 'application/json',
        'X-Requested-With': 'XMLHttpRequest'
    };

    options.headers = { ...defaultHeaders, ...options.headers };

    try {
        const response = await fetch(url, options);
        const data = await response.json();

        if (!response.ok) {
            // Handle HTTP errors (400, 403, 404, 500)
            const errorMsg = data.error || data.message || `Erreur serveur (${response.status})`;
            showNotification(errorMsg, 'error');
            return { error: true, message: errorMsg, status: response.status };
        }

        return data; // Success
    } catch (error) {
        // Handle Network errors or parsing errors
        console.error("Fetch Error:", error);
        showNotification("Impossible de contacter le serveur. Vérifiez votre connexion.", "error");
        return { error: true, message: "Erreur réseau" };
    }
};

// 3. UTILITIES
function formatCurrency(num) {
    if (num === null || num === undefined) return '0';
    return new Intl.NumberFormat('fr-FR').format(Math.round(num)) + ' FCFA';
}

// Confirmation avant action sensible
window.safeAction = function(callback, message = "Voulez-vous vraiment effectuer cette action ?") {
    if (confirm(message)) {
        callback();
    }
};

// Initialisation globale
document.addEventListener('DOMContentLoaded', () => {
    console.log("GesByMoulz UI Engine Initialized");
    
    // Clean up old Bootstrap 5 tooltips/popovers if any
    const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.map(t => new bootstrap.Tooltip(t));
});
