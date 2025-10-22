// background.js - Background script for PostCrossing Tab Sorter

// Listen for messages from popup
browser.runtime.onMessage.addListener(async (message, sender, sendResponse) => {
  if (message.action === 'getTabsInfo') {
    const result = await getTabsInfo();
    return Promise.resolve(result);
  } else if (message.action === 'sortTabs') {
    const result = await sortTabs();
    return Promise.resolve(result);
  }
});

// Get information about PostCrossing tabs
async function getTabsInfo() {
  try {
    const tabs = await browser.tabs.query({ 
      currentWindow: true,
      url: '*://www.postcrossing.com/postcards/*' 
    });
    
    const tabsData = tabs.map(tab => {
      const info = extractPostcardInfo(tab.url);
      return {
        id: tab.id,
        index: tab.index,
        url: tab.url,
        info: info
      };
    }).filter(t => t.info !== null);

    // Sort by country code, then by number
    tabsData.sort((a, b) => {
      if (a.info.countryCode !== b.info.countryCode) {
        return a.info.countryCode.localeCompare(b.info.countryCode);
      }
      return a.info.number - b.info.number;
    });

    return {
      success: true,
      count: tabsData.length,
      tabs: tabsData
    };
  } catch (error) {
    console.error('Error in getTabsInfo:', error);
    return {
      success: false,
      message: error.message
    };
  }
}

// Sort PostCrossing tabs
async function sortTabs() {
  try {
    const response = await getTabsInfo();
    
    if (!response.success || response.count === 0) {
      return { success: false, message: 'No PostCrossing tabs found' };
    }

    // Get the minimum index among all PostCrossing tabs
    const minIndex = Math.min(...response.tabs.map(t => t.index));

    // Move tabs to their sorted positions
    // We need to move them in reverse order to maintain correct positioning
    for (let i = response.tabs.length - 1; i >= 0; i--) {
      const tab = response.tabs[i];
      const newIndex = minIndex + i;
      
      console.log(`Moving tab ${tab.info.fullId} from index ${tab.index} to ${newIndex}`);
      await browser.tabs.move(tab.id, { index: newIndex });
      
      // Small delay to ensure tab moves complete
      await new Promise(resolve => setTimeout(resolve, 50));
    }

    return {
      success: true,
      message: `Sorted ${response.count} tabs successfully!`
    };
  } catch (error) {
    console.error('Error in sortTabs:', error);
    return {
      success: false,
      message: error.message
    };
  }
}

// Extract postcard info from URL
function extractPostcardInfo(url) {
  const match = url.match(/postcards\/([A-Z]{2})-(\d+)/);
  if (!match) return null;

  return {
    countryCode: match[1],
    number: parseInt(match[2]),
    fullId: `${match[1]}-${match[2]}`
  };
}

// Listen for browser action click (icon click)
browser.browserAction.onClicked.addListener(async () => {
  const result = await sortTabs();
  if (result.success) {
    console.log('Tabs sorted successfully');
  } else {
    console.error('Failed to sort tabs:', result.message);
  }
});