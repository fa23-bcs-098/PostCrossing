// popup.js - Popup script for PostCrossing Tab Sorter

const contentDiv = document.getElementById('content');

// Country code to flag emoji mapping
const countryFlags = {
  'US': '🇺🇸', 'CN': '🇨🇳', 'DE': '🇩🇪', 'JP': '🇯🇵', 'UK': '🇬🇧',
  'FR': '🇫🇷', 'BR': '🇧🇷', 'CL': '🇨🇱', 'IN': '🇮🇳', 'AU': '🇦🇺',
  'CA': '🇨🇦', 'ES': '🇪🇸', 'IT': '🇮🇹', 'RU': '🇷🇺', 'NL': '🇳🇱',
  'BE': '🇧🇪', 'SE': '🇸🇪', 'NO': '🇳🇴', 'FI': '🇫🇮', 'DK': '🇩🇰',
  'PL': '🇵🇱', 'PT': '🇵🇹', 'GR': '🇬🇷', 'TR': '🇹🇷', 'TH': '🇹🇭',
  'SG': '🇸🇬', 'MY': '🇲🇾', 'ID': '🇮🇩', 'KR': '🇰🇷', 'TW': '🇹🇼',
  'NZ': '🇳🇿', 'ZA': '🇿🇦', 'MX': '🇲🇽', 'AR': '🇦🇷', 'CO': '🇨🇴'
};

function getFlag(countryCode) {
  return countryFlags[countryCode] || '🌍';
}

/**
 * Display tabs information
 */
function displayTabsInfo(tabsData) {
  if (tabsData.count === 0) {
    contentDiv.innerHTML = `
      <div class="empty-state">
        <div class="empty-icon">📭</div>
        <p>No PostCrossing postcard tabs found.</p>
        <p style="font-size: 12px; opacity: 0.8;">Open some postcard pages and try again!</p>
      </div>
      <button id="refreshBtn">🔄 Refresh</button>
    `;
    
    document.getElementById('refreshBtn').addEventListener('click', loadTabsInfo);
    return;
  }

  // Group tabs by country
  const groupedByCountry = {};
  tabsData.tabs.forEach(tab => {
    const country = tab.info.countryCode;
    if (!groupedByCountry[country]) {
      groupedByCountry[country] = [];
    }
    groupedByCountry[country].push(tab);
  });

  const countriesCount = Object.keys(groupedByCountry).length;

  contentDiv.innerHTML = `
    <div class="info-box">
      <div class="info-row">
        <span class="info-label">Postcard Tabs:</span>
        <span class="info-value">${tabsData.count}</span>
      </div>
      <div class="info-row">
        <span class="info-label">Countries:</span>
        <span class="info-value">${countriesCount}</span>
      </div>
    </div>

    <div class="tabs-list" id="tabsList"></div>

    <button id="sortBtn">✨ Sort Tabs</button>
  `;

  // Display tabs
  const tabsList = document.getElementById('tabsList');
  tabsData.tabs.forEach(tab => {
    const tabItem = document.createElement('div');
    tabItem.className = 'tab-item';
    tabItem.innerHTML = `
      <div>
        <span class="country-flag">${getFlag(tab.info.countryCode)}</span>
        <span class="postcard-id">${tab.info.fullId}</span>
      </div>
      <span style="opacity: 0.7; font-size: 11px;">Index: ${tab.index}</span>
    `;
    tabsList.appendChild(tabItem);
  });

  // Add sort button listener
  document.getElementById('sortBtn').addEventListener('click', sortTabs);
}

/**
 * Display message
 */
function displayMessage(message, type = 'info') {
  const existingMessage = document.querySelector('.message');
  if (existingMessage) {
    existingMessage.remove();
  }

  const messageDiv = document.createElement('div');
  messageDiv.className = `message ${type}`;
  messageDiv.textContent = message;

  const container = document.querySelector('.container');
  const content = document.getElementById('content');
  container.insertBefore(messageDiv, content);

  // Auto-remove after 3 seconds
  setTimeout(() => {
    if (messageDiv.parentNode) {
      messageDiv.remove();
    }
  }, 3000);
}

/**
 * Load tabs information
 */
async function loadTabsInfo() {
  try {
    contentDiv.innerHTML = `
      <div class="loading">
        <div class="spinner"></div>
        <div>Loading tabs...</div>
      </div>
    `;

    const response = await browser.runtime.sendMessage({ action: 'getTabsInfo' });

    if (response && response.success) {
      displayTabsInfo(response);
    } else {
      throw new Error(response?.message || 'Failed to load tabs');
    }
  } catch (error) {
    console.error('Error loading tabs:', error);
    contentDiv.innerHTML = `
      <div class="empty-state">
        <div class="empty-icon">⚠️</div>
        <p>Error loading tabs</p>
        <p style="font-size: 12px; opacity: 0.8;">${error.message}</p>
      </div>
      <button id="retryBtn">🔄 Retry</button>
    `;
    
    document.getElementById('retryBtn').addEventListener('click', loadTabsInfo);
  }
}

/**
 * Sort tabs
 */
async function sortTabs() {
  const sortBtn = document.getElementById('sortBtn');
  sortBtn.disabled = true;
  sortBtn.textContent = '⏳ Sorting...';

  try {
    const response = await browser.runtime.sendMessage({ action: 'sortTabs' });

    if (response && response.success) {
      displayMessage(`✅ ${response.message}`, 'success');
      
      // Reload tabs info after sorting
      setTimeout(() => {
        loadTabsInfo();
      }, 500);
    } else {
      displayMessage(`❌ ${response?.message || 'Failed to sort'}`, 'error');
      sortBtn.disabled = false;
      sortBtn.textContent = '✨ Sort Tabs';
    }
  } catch (error) {
    console.error('Error sorting tabs:', error);
    displayMessage(`❌ Error: ${error.message}`, 'error');
    sortBtn.disabled = false;
    sortBtn.textContent = '✨ Sort Tabs';
  }
}

// Initialize on load
document.addEventListener('DOMContentLoaded', () => {
  console.log('Popup loaded');
  loadTabsInfo();
});