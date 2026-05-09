import { schemes as fallbackSchemes, jobs as fallbackJobs, workflowSteps } from './data.js';

const token = localStorage.getItem('communityai_token') || '';
const authHeaders = token ? { Authorization: `Bearer ${token}` } : {};
let profile = {
    name: 'Demo Citizen',
    age: '24',
    state: 'Karnataka',
    occupation: 'Student',
    education: 'Graduate',
    qualification: 'Graduate',
    expected_salary: '400000',
    field_type: 'Technology',
    skills: 'React, JavaScript, CSS',
    income: '450000',
    profile_completed: ''
};
let allSchemes = [];
let allJobs = [];

const knownSchemeApplyUrls = [
    {
        keywords: ['pradhan mantri kaushal vikas yojana', 'pmkvy'],
        url: 'https://www.skillindiadigital.gov.in/home'
    },
    {
        keywords: ['stand-up india', 'stand up india'],
        url: 'https://www.standupmitra.in/'
    }
];

const views = document.querySelectorAll('.view-content');
const viewButtons = document.querySelectorAll('.view-btn');
const viewTitle = document.getElementById('view-title');
const schemesGrid = document.getElementById('schemes-grid');
const jobsGrid = document.getElementById('jobs-grid');
const chatMessages = document.getElementById('chat-messages');
const chatInput = document.getElementById('chat-input');
const sendBtn = document.getElementById('send-btn');
const voiceBtn = document.getElementById('voice-btn');
const profileForm = document.getElementById('profile-form');
const notification = document.getElementById('notification');
const notificationText = document.getElementById('notification-text');
const globalSearch = document.getElementById('global-search');
const schemeCategoryFilter = document.getElementById('scheme-category-filter');
const schemeStateFilter = document.getElementById('scheme-state-filter');
const jobLocationFilter = document.getElementById('job-location-filter');
const jobMinMatchFilter = document.getElementById('job-min-match-filter');
const clearFiltersBtn = document.getElementById('clear-filters');
const whatsappReminderBtn = document.getElementById('whatsapp-reminder-btn');
const emailDigestBtn = document.getElementById('email-digest-btn');
const onboardingModal = document.getElementById('onboarding-modal');
const onboardingForm = document.getElementById('onboarding-form');
const skipOnboardingBtn = document.getElementById('skip-onboarding');

function showToast(text) {
    notificationText.textContent = text;
    notification.classList.remove('translate-y-32');
    setTimeout(() => notification.classList.add('translate-y-32'), 2800);
}

function normalizeText(value) {
    return String(value || '').toLowerCase().trim();
}

function escapeHtml(value) {
    return String(value || '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
}

function normalizeExternalUrl(value, base = '') {
    const url = String(value || '').trim();
    if (!url) return '';
    if (/^https?:\/\//i.test(url)) return url;
    if (url.startsWith('//')) return `https:${url}`;
    if (base && /^https?:\/\//i.test(base)) {
        try {
            return new URL(url, base).href;
        } catch (error) {
            return '';
        }
    }
    return '';
}

function isDocumentUrl(url) {
    try {
        return /\.(pdf|doc|docx|xls|xlsx|ppt|pptx)(?:$|[?#])/i.test(new URL(url).pathname);
    } catch (error) {
        return false;
    }
}

function knownSchemeApplyUrl(scheme) {
    const text = `${scheme.name || ''} ${scheme.slug || ''}`.toLowerCase();
    const match = knownSchemeApplyUrls.find((entry) => (
        entry.keywords.some((keyword) => text.includes(keyword))
    ));
    return match?.url || '';
}

function buildSearchUrl(query) {
    return `https://www.google.com/search?q=${encodeURIComponent(query)}`;
}

function isMySchemeUrl(url) {
    try {
        return new URL(url).hostname.endsWith('myscheme.gov.in');
    } catch (error) {
        return false;
    }
}

function buildSchemeDetailsUrl(scheme) {
    const sourceUrl = normalizeExternalUrl(scheme.source_url);
    const applyUrl = normalizeExternalUrl(scheme.apply_url, sourceUrl);
    return sourceUrl || applyUrl || buildSearchUrl(`${scheme.name} government scheme details`);
}

function buildApplyUrl(item, type) {
    const sourceUrl = normalizeExternalUrl(item.source_url);
    const applyUrl = normalizeExternalUrl(item.apply_url, sourceUrl);

    if (type === 'scheme') {
        const knownUrl = knownSchemeApplyUrl(item);
        if (knownUrl) return knownUrl;
    }
    if (type === 'scheme' && isMySchemeUrl(sourceUrl)) {
        return sourceUrl;
    }
    if (applyUrl && !isDocumentUrl(applyUrl)) return applyUrl;
    if (sourceUrl) return sourceUrl;
    const query = type === 'scheme'
        ? `${item.name} government scheme apply`
        : `${item.title} ${item.company} job apply`;
    return buildSearchUrl(query);
}

function splitCategories(value) {
    return String(value || '')
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean);
}

function refreshSchemeCategoryOptions() {
    if (!schemeCategoryFilter) return;
    const current = schemeCategoryFilter.value;
    const categories = [...new Set(allSchemes.flatMap((scheme) => splitCategories(scheme.category)))].sort();
    schemeCategoryFilter.innerHTML = '<option value="">All Categories</option>' + categories
        .map((category) => `<option value="${escapeHtml(category)}">${escapeHtml(category)}</option>`)
        .join('');
    if (categories.includes(current)) {
        schemeCategoryFilter.value = current;
    }
}

function updateProfileName() {
    const nameLabel = document.querySelector('aside p.text-sm.font-bold');
    if (nameLabel) nameLabel.textContent = profile.name || 'Citizen';
}

function isProfileComplete(data = profile) {
    return Boolean(
        data.profile_completed === 'true' &&
        data.name &&
        data.age &&
        data.state &&
        (data.qualification || data.education) &&
        data.expected_salary &&
        data.field_type
    );
}

function fillForm(form, data) {
    Object.entries(data).forEach(([key, value]) => {
        const field = form.elements[key];
        if (field) field.value = value || '';
    });
}

function syncProfileForms() {
    profile.education = profile.qualification || profile.education || '';
    fillForm(profileForm, profile);
    fillForm(onboardingForm, profile);
}

function setView(viewName) {
    views.forEach((view) => view.classList.toggle('hidden', view.id !== `view-${viewName}`));
    viewButtons.forEach((button) => button.classList.toggle('active', button.dataset.view === viewName));
    viewTitle.textContent = {
        chat: 'AI Assistant',
        schemes: 'Government Schemes',
        jobs: 'Local Jobs',
        workflow: 'AI Workflow'
    }[viewName];
}

function badgeClass(status = '') {
    const lowered = status.toLowerCase();
    if (lowered.includes('high') || lowered.includes('eligible')) return 'bg-emerald-500/10 text-emerald-600';
    return 'bg-indigo-500/10 text-indigo-600';
}

function renderEmpty(container, label) {
    container.innerHTML = `
        <div class="col-span-full glass border border-slate-200 dark:border-slate-800 rounded-3xl p-8 text-center">
            <p class="text-lg font-bold mb-2">No ${label} found</p>
            <p class="text-slate-500">Try clearing search or filters.</p>
        </div>
    `;
}

function renderSchemes(items) {
    if (!items.length) {
        renderEmpty(schemesGrid, 'schemes');
        return;
    }

    schemesGrid.innerHTML = items.map((scheme) => `
        <article class="glass-card bg-white/75 dark:bg-slate-900/75 border border-slate-200 dark:border-slate-800 rounded-3xl p-6">
            <div class="flex items-start justify-between gap-4 mb-5">
                <div>
                    <p class="text-xs font-bold uppercase tracking-[0.2em] text-slate-400">${scheme.category || 'Scheme'}</p>
                    <h4 class="text-xl font-bold mt-2">${scheme.name}</h4>
                </div>
                <span class="${badgeClass(scheme.status)} px-3 py-1 rounded-full text-xs font-bold whitespace-nowrap">${scheme.matchScore ? `${scheme.matchScore}%` : (scheme.status || 'Eligible')}</span>
            </div>
            ${scheme.rankLabel ? `<p class="inline-flex mb-4 px-3 py-1 rounded-full bg-emerald-500/10 text-emerald-600 text-xs font-bold">${scheme.rankLabel}</p>` : ''}
            <p class="text-sm text-slate-600 dark:text-slate-400 mb-4">${scheme.benefits || scheme.description || ''}</p>
            <div class="space-y-3 text-sm">
                <p><span class="font-bold">Eligibility:</span> ${scheme.eligibility || 'Based on profile match'}</p>
                <p><span class="font-bold">Required Documents:</span> ${(scheme.documents || []).join(', ') || 'Aadhaar, income proof'}</p>
                ${scheme.matchReasons?.length ? `<p><span class="font-bold">Why ranked:</span> ${scheme.matchReasons.join('; ')}</p>` : ''}
            </div>
            <a href="${escapeHtml(buildApplyUrl(scheme, 'scheme'))}" target="_blank" rel="noreferrer" class="mt-6 w-full inline-flex justify-center bg-primary text-white rounded-2xl py-3 font-bold hover:bg-indigo-700 transition-all">Apply</a>
        </article>
    `).join('');
}

function renderJobs(items) {
    if (!items.length) {
        renderEmpty(jobsGrid, 'jobs');
        return;
    }

    jobsGrid.innerHTML = items.map((job) => `
        <article class="glass-card bg-white/75 dark:bg-slate-900/75 border border-slate-200 dark:border-slate-800 rounded-3xl p-6">
            <div class="flex items-start justify-between gap-4 mb-5">
                <div>
                    <p class="text-xs font-bold uppercase tracking-[0.2em] text-slate-400">${job.company}</p>
                    <h4 class="text-xl font-bold mt-2">${job.title}</h4>
                </div>
                <span class="bg-blue-500/10 text-blue-600 px-3 py-1 rounded-full text-xs font-bold whitespace-nowrap">${job.match || job.match_percent || 0}% Match</span>
            </div>
            <p class="text-sm text-slate-600 dark:text-slate-400 mb-4">${job.location} - ${job.job_type || job.type || 'Full-time'}</p>
            <div class="flex flex-wrap gap-2 mb-6">
                ${(job.skills || []).map((skill) => `<span class="px-3 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-xs font-semibold">${skill}</span>`).join('')}
            </div>
            <a href="${escapeHtml(buildApplyUrl(job, 'job'))}" target="_blank" rel="noreferrer" class="w-full inline-flex justify-center bg-slate-900 text-white dark:bg-white dark:text-slate-900 rounded-2xl py-3 font-bold hover:opacity-90 transition-all">Apply</a>
        </article>
    `).join('');
}

function itemMatchesSearch(item, query) {
    if (!query) return true;
    return normalizeText(JSON.stringify(item)).includes(query);
}

function applyFilters() {
    const query = normalizeText(globalSearch?.value);
    const category = schemeCategoryFilter?.value || '';
    const state = normalizeText(schemeStateFilter?.value);
    const location = normalizeText(jobLocationFilter?.value);
    const minMatch = Number(jobMinMatchFilter?.value || 0);

    const filteredSchemes = allSchemes.filter((scheme) => {
        const categoryMatch = !category || splitCategories(scheme.category).some((item) => item.toLowerCase().includes(category.toLowerCase()));
        const stateMatch = !state || normalizeText(scheme.state || profile.state || '').includes(state);
        return categoryMatch && stateMatch && itemMatchesSearch(scheme, query);
    });

    const filteredJobs = allJobs.filter((job) => {
        const matchScore = Number(job.match || job.match_percent || 0);
        const locationMatch = !location || normalizeText(job.location).includes(location);
        return locationMatch && matchScore >= minMatch && itemMatchesSearch(job, query);
    });

    renderSchemes(filteredSchemes);
    renderJobs(filteredJobs);
}

function renderWorkflow() {
    const nodes = workflowSteps.map((step, index) => `
        <div class="workflow-node flex flex-col items-center text-center gap-3">
            <div class="w-16 h-16 rounded-3xl bg-primary/10 text-primary flex items-center justify-center border border-primary/20">
                <i data-lucide="${step.icon}" class="w-7 h-7"></i>
            </div>
            <p class="text-sm font-bold">${step.name}</p>
        </div>
        ${index < workflowSteps.length - 1 ? '<div class="hidden md:block h-px flex-1 bg-gradient-to-r from-primary/60 to-emerald-400/60"></div>' : ''}
    `).join('');

    document.getElementById('workflow-viz').innerHTML = `
        <div class="flex flex-col md:flex-row items-center gap-6">${nodes}</div>
    `;
    lucide.createIcons();
}

function addMessage(sender, text) {
    const bubble = document.createElement('div');
    bubble.className = `chat-bubble ${sender}`;
    bubble.textContent = text;
    chatMessages.appendChild(bubble);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function addSchemeActionCards(schemes = []) {
    if (!schemes.length) return;

    const bubble = document.createElement('div');
    bubble.className = 'chat-bubble ai scheme-suggestions';
    bubble.innerHTML = schemes.slice(0, 3).map((scheme) => {
        const detailsUrl = buildSchemeDetailsUrl(scheme);
        const applyUrl = buildApplyUrl(scheme, 'scheme');
        const reasons = scheme.matchReasons?.length
            ? `<p class="scheme-suggestion-reason">${escapeHtml(scheme.matchReasons[0])}</p>`
            : '';

        return `
            <article class="scheme-suggestion-card">
                <div>
                    <p class="scheme-suggestion-meta">${escapeHtml(scheme.category || 'Government Scheme')} ${scheme.matchScore ? `• ${scheme.matchScore}% match` : ''}</p>
                    <h4>${escapeHtml(scheme.name)}</h4>
                    ${reasons}
                </div>
                <div class="scheme-suggestion-actions">
                    <a href="${escapeHtml(detailsUrl)}" target="_blank" rel="noreferrer" title="Open official details">
                        <i data-lucide="external-link" class="w-4 h-4"></i>
                        <span>Details</span>
                    </a>
                    <a href="${escapeHtml(applyUrl)}" target="_blank" rel="noreferrer" title="Open application page">
                        <i data-lucide="send" class="w-4 h-4"></i>
                        <span>Apply</span>
                    </a>
                </div>
            </article>
        `;
    }).join('');

    chatMessages.appendChild(bubble);
    lucide.createIcons();
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function renderAgentResults(data) {
    const rankedSchemes = data.rankedSchemes?.length ? data.rankedSchemes : data.schemes;
    if (rankedSchemes?.length) {
        allSchemes = rankedSchemes;
        renderSchemes(allSchemes);
        addSchemeActionCards(data.schemes?.length ? data.schemes : rankedSchemes);
    }
    if (data.jobs?.length) {
        allJobs = data.jobs;
        renderJobs(allJobs);
    }

    if (data.documentChecklist?.length) {
        addMessage('ai', `Document checklist: ${data.documentChecklist.join(', ')}.`);
    }
    if (data.reminders?.length) {
        addMessage('ai', `Reminder ready: ${data.reminders[0].title} via ${data.reminders[0].channel}.`);
    }
}

async function sendChat() {
    const message = chatInput.value.trim();
    if (!message) return;
    addMessage('user', message);
    chatInput.value = '';
    sendBtn.disabled = true;
    addMessage('ai', 'Thinking...');

    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...authHeaders },
            body: JSON.stringify({ message, profile })
        });
        const data = await response.json();
        chatMessages.lastElementChild.remove();
        addMessage('ai', data.response || 'I found matching schemes and jobs for your profile.');
        renderAgentResults(data);
    } catch (error) {
        chatMessages.lastElementChild.remove();
        addMessage('ai', 'The local AI service is not reachable right now.');
    } finally {
        sendBtn.disabled = false;
    }
}

async function loadData() {
    try {
        const [schemeResponse, jobResponse] = await Promise.all([
            fetch('/api/schemes'),
            fetch('/api/jobs')
        ]);
        const [schemeData, jobData] = await Promise.all([schemeResponse.json(), jobResponse.json()]);
        allSchemes = schemeData.length ? schemeData : fallbackSchemes;
        allJobs = jobData.length ? jobData : fallbackJobs;
    } catch (error) {
        allSchemes = fallbackSchemes;
        allJobs = fallbackJobs;
    }
    refreshSchemeCategoryOptions();
    applyFilters();
}

async function recommendForProfile(showMessage = false) {
    try {
        const response = await fetch('/api/recommendations', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...authHeaders },
            body: JSON.stringify({ profile })
        });
        const data = await response.json();
        renderAgentResults(data);
        if (showMessage) {
            addMessage('ai', data.response || 'I ranked the best schemes for your profile.');
            setView('schemes');
            showToast('Schemes ranked for your profile.');
        }
    } catch (error) {
        applyFilters();
        if (showMessage) showToast('Could not refresh personalized rankings.');
    }
}

async function hydrateUser() {
    const savedUser = localStorage.getItem('communityai_user');
    if (savedUser) {
        try {
            const user = JSON.parse(savedUser);
            profile = { ...profile, ...(user.profile || {}) };
        } catch (error) {}
    }

    if (token) {
        try {
            const response = await fetch('/api/me', { headers: authHeaders });
            if (response.ok) {
                const data = await response.json();
                profile = { ...profile, ...(data.user.profile || {}) };
                localStorage.setItem('communityai_user', JSON.stringify(data.user));
            }
        } catch (error) {}
    }

    if (!profile.qualification) profile.qualification = profile.education;
    syncProfileForms();
    updateProfileName();

    if (token && !isProfileComplete(profile)) {
        onboardingModal.classList.remove('hidden');
    }
}

async function saveProfile(nextProfile, options = {}) {
    profile = {
        ...profile,
        ...nextProfile,
        education: nextProfile.qualification || nextProfile.education || profile.education,
        profile_completed: 'true'
    };
    localStorage.setItem('communityai_profile', JSON.stringify(profile));
    syncProfileForms();
    updateProfileName();

    if (token) {
        const response = await fetch('/api/profile', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...authHeaders },
            body: JSON.stringify(profile)
        });
        if (!response.ok) throw new Error('Profile save failed');
        const data = await response.json();
        profile = { ...profile, ...(data.profile || {}) };
        syncProfileForms();
    }

    if (options.refreshRecommendations) {
        await recommendForProfile(true);
    }
}

function setupVoiceInput() {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        voiceBtn.addEventListener('click', () => showToast('Voice input is not supported in this browser.'));
        return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = 'en-IN';
    recognition.interimResults = false;

    recognition.addEventListener('start', () => {
        voiceBtn.classList.add('text-primary');
        showToast('Listening...');
    });
    recognition.addEventListener('end', () => voiceBtn.classList.remove('text-primary'));
    recognition.addEventListener('result', (event) => {
        chatInput.value = event.results[0][0].transcript;
        chatInput.focus();
    });
    recognition.addEventListener('error', () => showToast('Voice input could not start.'));
    voiceBtn.addEventListener('click', () => recognition.start());
}

viewButtons.forEach((button) => button.addEventListener('click', () => setView(button.dataset.view)));
sendBtn.addEventListener('click', sendChat);
chatInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') sendChat();
});

[globalSearch, schemeCategoryFilter, schemeStateFilter, jobLocationFilter, jobMinMatchFilter].forEach((control) => {
    control?.addEventListener('input', applyFilters);
    control?.addEventListener('change', applyFilters);
});

clearFiltersBtn.addEventListener('click', () => {
    globalSearch.value = '';
    schemeCategoryFilter.value = '';
    schemeStateFilter.value = '';
    jobLocationFilter.value = '';
    jobMinMatchFilter.value = '0';
    applyFilters();
    showToast('Filters cleared.');
});

profileForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
        await saveProfile(Object.fromEntries(new FormData(profileForm).entries()), { refreshRecommendations: true });
    } catch (error) {
        showToast('Profile saved locally for this demo.');
    }
});

onboardingForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
        await saveProfile(Object.fromEntries(new FormData(onboardingForm).entries()), { refreshRecommendations: true });
        onboardingModal.classList.add('hidden');
    } catch (error) {
        showToast('Could not save profile. Please try again.');
    }
});

skipOnboardingBtn.addEventListener('click', () => {
    onboardingModal.classList.add('hidden');
    showToast('You can complete personalization from the profile button.');
});

whatsappReminderBtn.addEventListener('click', () => {
    const text = `CommunityAI reminder: check your scheme/job documents for ${profile.name || 'your profile'}.`;
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noreferrer');
    showToast('WhatsApp reminder draft opened.');
});

emailDigestBtn.addEventListener('click', () => {
    const subject = 'CommunityAI opportunity digest';
    const body = `Hi ${profile.name || 'there'},%0D%0A%0D%0AHere is your CommunityAI reminder to review recommended schemes, jobs, and required documents.`;
    window.location.href = `mailto:?subject=${encodeURIComponent(subject)}&body=${body}`;
    showToast('Email digest draft opened.');
});

document.getElementById('logout-btn').addEventListener('click', async () => {
    if (token) {
        await fetch('/api/auth/logout', { method: 'POST', headers: authHeaders });
    }
    localStorage.removeItem('communityai_token');
    localStorage.removeItem('communityai_user');
    location.href = 'index.html';
});

setupVoiceInput();
await hydrateUser();
await loadData();
if (isProfileComplete(profile)) {
    await recommendForProfile(false);
}
renderWorkflow();
