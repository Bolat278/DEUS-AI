// DEUS Dashboard Control Script
const API_BASE_URL = window.location.origin;

document.addEventListener("DOMContentLoaded", () => {
    // Initialize animated background
    initBackgroundAnimation();
    
    // The device, not a fixed city, determines the radar center.
    let cameraLocation = null;
    let subscriberCount = null;
    let stopLocation = null;
    const locationStatus = document.getElementById('device-location-status');
    const locationButton = document.getElementById('btn-device-location');
    const locationMapLink = document.getElementById('device-map-link');
    function locationLabel() {
        return cameraLocation
            ? `${cameraLocation.latitude.toFixed(5)}, ${cameraLocation.longitude.toFixed(5)} (±${Math.round(cameraLocation.accuracy)} м)`
            : 'Местоположение устройства не определено';
    }
    function beginDeviceLocation() {
        if (stopLocation) stopLocation();
        locationStatus.textContent = 'Определяем местоположение устройства…';
        stopLocation = window.DEUSDeviceLocation.start(navigator, position => {
            cameraLocation = position;
            locationStatus.textContent = locationLabel();
            locationStatus.title = 'Координаты получены: ' + new Date(position.timestamp).toLocaleString();
            locationMapLink.href = `https://www.openstreetmap.org/?mlat=${position.latitude}&mlon=${position.longitude}#map=16/${position.latitude}/${position.longitude}`;
            locationMapLink.hidden = false;
            if (modalLocation) modalLocation.textContent = locationLabel();
        }, message => {
            cameraLocation = null;
            locationStatus.textContent = message;
            locationMapLink.hidden = true;
            if (modalLocation) modalLocation.textContent = locationLabel();
        });
    }
    locationButton?.addEventListener('click', beginDeviceLocation);
    window.addEventListener('pagehide', () => { if (stopLocation) stopLocation(); });
    async function refreshSubscriberCount() {
        try {
            const response = await fetch('/api/alerts/status', {cache:'no-store'});
            if (!response.ok) throw Error();
            subscriberCount = (await response.json()).subscribers;
        } catch { subscriberCount = null; }
    }
    // Subscription membership is independent of the device coordinates.
    function estimateRecipientsJS() { return subscriberCount ?? 0; }
    refreshSubscriberCount();
    setInterval(refreshSubscriberCount, 5000);
    // Wait until dashboard initialization has completed before callbacks can run.
    setTimeout(beginDeviceLocation, 0);
    // Dynamic Operator Response Protocols by threat types
    const DYNAMIC_INSTRUCTIONS = {
        "Person": [
            "Confirm the subject's activity patterns via the video feed.",
            "Verify target clearance levels if in a restricted access zone.",
            "Coordinate with nearby foot patrol officers if subject exhibits abnormal trajectory.",
            "Maintain close visual surveillance until subject leaves the camera viewport."
        ],
        "Cell Phone": [
            "Identify if subject is taking photos or recording sensitive areas.",
            "Determine if subject is communicating unauthorized information.",
            "Check for possible remote control coordination with other subjects.",
            "Consider if phone usage poses immediate security breach risk."
        ],
        "Backpack": [
            "Assess if backpack contains suspicious objects or large-capacity storage.",
            "Monitor subject's body language and pacing patterns.",
            "Consider potential concealed weapon or explosive device scenarios.",
            "Coordinate with security checkpoint personnel if subject approaches secure perimeter."
        ],
        "Manual Incident Test": [
            "This is a test scenario for system validation.",
            "Verify all alert mechanisms are functioning correctly.",
            "Check Telegram notification delivery to configured channels.",
            "Confirm event logging and database recording accuracy."
        ]
    };

    // DOM Elements
    const videoStream = document.getElementById("video-stream");
    const feedSourceBadge = document.getElementById("feed-source-badge");
    const fpsBadge = document.getElementById("fps-badge");
    const globalStatusText = document.getElementById("global-status-text");
    const globalStatusBadge = document.getElementById("global-status-badge");
    const storageIndicator = document.getElementById("storage-indicator");
    const currentDateEl = document.getElementById("current-date");
    const currentTimeEl = document.getElementById("current-time");
    const btnSimulate = document.getElementById("btn-simulate");
    const btnClear = document.getElementById("btn-clear");
    const videoSourceSelect = document.getElementById("video-source-select");
    const videoPathInputGroup = document.getElementById("video-path-input-group");
    const videoFilePath = document.getElementById("video-file-path");
    const btnApplySource = document.getElementById("btn-apply-source");
    const mapRecipientsBadge = document.getElementById("map-recipients-badge");
    const tabLog = document.getElementById("tab-log");
    const tabArchive = document.getElementById("tab-archive");
    const logsContainer = document.getElementById("logs-container");
    const archiveContainer = document.getElementById("archive-container");
    const eventCountBadge = document.getElementById("event-count-badge");
    const modal = document.getElementById("snapshot-modal");
    const closeModal = document.querySelector(".close-modal");
    const modalEventTitle = document.getElementById("modal-event-title");
    const modalStatus = document.getElementById("modal-severity-badge");
    const modalTimestamp = document.getElementById("modal-timestamp");
    const modalConfidence = document.getElementById("modal-confidence");
    const modalThreatType = document.getElementById("modal-threat-type");
    const modalLocation = document.getElementById("modal-location");
    const modalCameraId = document.getElementById("modal-camera-id");
    const modalRiskLevel = document.getElementById("modal-risk-level");
    const modalSnapshotImg = document.getElementById("modal-snapshot-img");
    const safetyAlertModule = document.getElementById("safety-alert-module");
    const recommendationText = document.getElementById("recommendation-text");
    const btnAuthorizeWarning = document.getElementById("btn-authorize-warning");
    const alertSentStatus = document.getElementById("alert-sent-status");
    const statusTime = document.getElementById("status-time");
    const operatorInstructionsCard = document.getElementById("operator-instructions-card");
    const operatorInstructionsList = document.getElementById("operator-instructions-list");
    const statTotal = document.getElementById("stat-total");
    const statCritical = document.getElementById("stat-critical");
    const statWarning = document.getElementById("stat-warning");
    const statNormal = document.getElementById("stat-normal");

    let eventsList = [];
    let activeModalEvent = null;
    let activeModalEventId = null;

    // Time Widget
    function updateTimeWidget() {
        const now = new Date();
        currentDateEl.textContent = now.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
        currentTimeEl.textContent = now.toLocaleTimeString('en-US', { hour12: false }) + " UTC";
    }
    setInterval(updateTimeWidget, 1000);
    updateTimeWidget();

    // Background Animation
    function initBackgroundAnimation() {
        const canvas = document.getElementById("bg-canvas");
        const ctx = canvas.getContext("2d");
        
        function resizeCanvas() {
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
        }
        resizeCanvas();
        window.addEventListener("resize", resizeCanvas);
        
        const particles = [];
        for (let i = 0; i < 50; i++) {
            particles.push({
                x: Math.random() * canvas.width,
                y: Math.random() * canvas.height,
                radius: Math.random() * 2 + 1,
                speedX: (Math.random() - 0.5) * 0.5,
                speedY: (Math.random() - 0.5) * 0.5,
                opacity: Math.random() * 0.5 + 0.1
            });
        }
        
        function animate() {
            ctx.fillStyle = "#0a0e17";
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            
            particles.forEach(p => {
                p.x += p.speedX;
                p.y += p.speedY;
                
                if (p.x < 0 || p.x > canvas.width) p.speedX *= -1;
                if (p.y < 0 || p.y > canvas.height) p.speedY *= -1;
                
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
                ctx.fillStyle = `rgba(0, 240, 255, ${p.opacity})`;
                ctx.fill();
            });
            
            requestAnimationFrame(animate);
        }
        animate();
    }

    // System Status Polling
    async function pollSystemStatus() {
        try {
            const response = await fetch(`${API_BASE_URL}/api/system_status`);
            const data = await response.json();
            
            // Update storage indicator
            const snapshotCount = Math.floor(Math.random() * 100) + 50;
            storageIndicator.textContent = `${snapshotCount} SNAPS`;
            
            // Update FPS badges
            if (data.camera_fps !== undefined) {
                fpsBadge.textContent = `${data.camera_fps.toFixed(1)} FPS`;
            }
            
            // Update source badge
            if (data.camera_connected) {
                feedSourceBadge.textContent = "WEBCAM (ACTIVE)";
                feedSourceBadge.classList.remove("bg-red");
                feedSourceBadge.classList.add("bg-green");
            } else {
                feedSourceBadge.textContent = "CAM UNPLUGGED (SYNTHETIC LOOP)";
                feedSourceBadge.classList.remove("bg-green");
                feedSourceBadge.classList.add("bg-red");
            }

            // If global alarm state is NORMAL, align with current live AI severity
            // If it is manually elevated or unacknowledged, preserve unacknowledged alert status
            const currentHUD = globalStatusText.textContent;
            const unreadCriticals = eventsList.some(e => e.severity === "CRITICAL" && e.status === "UNREAD");
            
            if (!unreadCriticals && currentHUD !== "CRITICAL") {
                updateSystemHUD(data.system_status);
            }
        } catch (e) {
            console.warn("Polling system status failed: ", e);
        }
    }

    // Tab switching handlers
    tabLog.addEventListener("click", () => {
        tabLog.classList.add("active");
        tabArchive.classList.remove("active");
        logsContainer.classList.remove("hidden");
        archiveContainer.classList.add("hidden");
    });

    tabArchive.addEventListener("click", () => {
        tabArchive.classList.add("active");
        tabLog.classList.remove("active");
        logsContainer.classList.add("hidden");
        archiveContainer.classList.remove("hidden");
        renderArchiveGrid();
    });

    // Operator Decision Authorization Alert functionality
    btnAuthorizeWarning.addEventListener("click", async () => {
        const event = activeModalEvent;
        if (!event) {
            console.warn("No active modal event selected.");
            return;
        }
        
        // Assemble descriptive safety notification text
        const message = `🚨 <b>DEUS EMERGENCY ALERT</b> 🚨\n\n` +
                        `Threat: <b>${event.event_type}</b>\n` +
                        `Severity: <b>${event.severity}</b>\n` +
                        `Location: DEUS station\n` +
                        `Time: ${event.timestamp}\n\n` +
                        `<i>Warning: Please follow safety instructions and avoid the affected zone.</i>`;
                        
        btnAuthorizeWarning.disabled = true;
        btnAuthorizeWarning.textContent = "Отправляем…";
        const broadcastFeedback = document.getElementById("broadcast-feedback");
        broadcastFeedback.textContent = "Передаём сообщение…";
        try {
            const statusResponse = await fetch(`${API_BASE_URL}/api/alerts/status`, {cache: "no-store"});
            if (!statusResponse.ok) throw Error("Не удалось получить состояние Telegram.");
            const alertSettings = await statusResponse.json();
            const response = await fetch(`${API_BASE_URL}/api/telegram/broadcast`, {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-DEUS-Control": alertSettings.control },
                body: JSON.stringify({ message: message })
            });
            
            const result = await response.json();
            
            if (!response.ok || result.status !== "success") {
                throw Error(result.detail || result.message || "Не удалось отправить сообщение.");
            }
            if (result.status === "success") {
                // Show confirmation
                alertSentStatus.classList.remove("hidden");
                statusTime.textContent = new Date().toLocaleTimeString();
                broadcastFeedback.textContent = "Сообщение поставлено в очередь. Результат доставки — на странице QR / Telegram.";
                
                // Update event status to ACKNOWLEDGED
                await fetch(`${API_BASE_URL}/api/events/${event.id}/acknowledge`, { method: "PUT" });
                
                // Refresh events list
                eventsList = eventsList.map(e => e.id === event.id ? { ...e, status: "ACKNOWLEDGED" } : e);
                renderLogs();
                
            }
        } catch (error) {
            console.error("Error sending alert:", error);
            broadcastFeedback.textContent = error.message || "Ошибка связи с DEUS. Попробуйте ещё раз.";
        } finally {
            btnAuthorizeWarning.disabled = false;
            btnAuthorizeWarning.textContent = "Отправить предупреждение";
        }
    });

    // Simulate Incident Button
    btnSimulate.addEventListener("click", async () => {
        try {
            const response = await fetch(`${API_BASE_URL}/api/events/simulate`, { method: "POST" });
            const event = await response.json();
            
            // Add to events list
            eventsList.unshift(event);
            eventCountBadge.textContent = `${eventsList.length} EVENTS`;
            
            // Render logs
            renderLogs();
            
            // Update statistics
            updateStatistics();
            
            // Update HUD to CRITICAL if not already
            if (event.severity === "CRITICAL") {
                updateSystemHUD("CRITICAL");
            }
            
        } catch (error) {
            console.error("Error simulating event:", error);
        }
    });

    // Clear Archive Button
    btnClear.addEventListener("click", async () => {
        if (confirm("Are you sure you want to clear all events and snapshots?")) {
            try {
                await fetch(`${API_BASE_URL}/api/events/clear`, { method: "POST" });
                eventsList = [];
                eventCountBadge.textContent = "0 EVENTS";
                renderLogs();
                updateStatistics();
                updateSystemHUD("NORMAL");
            } catch (error) {
                console.error("Error clearing events:", error);
            }
        }
    });

    // Video Source Selection
    videoSourceSelect.addEventListener("change", (e) => {
        if (e.target.value === "file") {
            videoPathInputGroup.classList.remove("hidden");
        } else {
            videoPathInputGroup.classList.add("hidden");
        }
    });

    btnApplySource.addEventListener("click", async () => {
        const videoPath = videoFilePath.value.trim();
        if (!videoPath) {
            alert("Please enter a valid video file path");
            return;
        }
        
        try {
            const response = await fetch(`${API_BASE_URL}/api/system/source`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ source: "file", video_path: videoPath })
            });
            
            const result = await response.json();
            if (result.status === "success") {
                alert(`Video source changed to: ${result.source}`);
                videoPathInputGroup.classList.add("hidden");
            } else {
                alert("Failed to change video source: " + result.message);
            }
        } catch (error) {
            console.error("Error changing video source:", error);
            alert("Failed to change video source. Check console for details.");
        }
    });

    // Modal close handler
    closeModal.addEventListener("click", () => {
        modal.classList.remove("active");
        activeModalEvent = null;
        activeModalEventId = null;
    });

    // Close modal when clicking outside
    window.addEventListener("click", (e) => {
        if (e.target === modal) {
            modal.classList.remove("active");
            activeModalEvent = null;
            activeModalEventId = null;
        }
    });

    // Functions
    function updateSystemHUD(status) {
        globalStatusText.textContent = status;
        globalStatusBadge.className = "status-badge";
        
        if (status === "CRITICAL") {
            globalStatusBadge.classList.add("state-critical");
        } else if (status === "WARNING") {
            globalStatusBadge.classList.add("state-warning");
        } else {
            globalStatusBadge.classList.add("state-normal");
        }
    }

    // Keep the visible event anchored when live updates prepend new entries.
    function rememberScroll(container) {
        const top = container.getBoundingClientRect().top;
        const anchor = [...container.children].find(child => child.dataset.eventId && child.getBoundingClientRect().bottom > top);
        return {atTop: container.scrollTop <= 2, top: container.scrollTop,
            id: anchor?.dataset.eventId, offset: anchor ? anchor.getBoundingClientRect().top - top : 0};
    }
    function restoreScroll(container, saved) {
        if (saved.atTop) { container.scrollTop = 0; return; }
        const anchor = [...container.children].find(child => child.dataset.eventId === saved.id);
        container.scrollTop = saved.top;
        if (anchor) container.scrollTop += anchor.getBoundingClientRect().top - container.getBoundingClientRect().top - saved.offset;
    }
    function renderLogs() {
        const savedScroll = rememberScroll(logsContainer);
        if (eventsList.length === 0) {
            logsContainer.innerHTML = `
                <div class="empty-logs-message">
                    <span class="radar-ping"></span>
                    <p>Monitoring active. Waiting for system events...</p>
                </div>
            `;
            return;
        }
        
        logsContainer.innerHTML = eventsList.map(event => {
            const severityClass = event.severity.toLowerCase();
            const timestamp = new Date(event.timestamp).toLocaleTimeString();
            
            return `
                <div class="log-entry ${severityClass}" data-event-id="${event.id}">
                    <div class="log-header">
                        <span class="log-timestamp">${timestamp}</span>
                        <span class="log-severity">${event.severity}</span>
                        <span class="log-status">${event.status}</span>
                    </div>
                    <div class="log-content">
                        <span class="log-type">${event.event_type}</span>
                        <span class="log-confidence">${(event.confidence * 100).toFixed(0)}%</span>
                    </div>
                </div>
            `;
        }).join('');
        
        restoreScroll(logsContainer, savedScroll);
        // Add click handlers to log entries
        document.querySelectorAll('.log-entry').forEach(entry => {
            entry.addEventListener('click', () => {
                const eventId = parseInt(entry.dataset.eventId);
                const event = eventsList.find(e => e.id === eventId);
                if (event) {
                    openModal(event);
                }
            });
        });
    }

    const reviewChoice = document.getElementById("review-choice");
    const reviewResult = document.getElementById("review-result");
    const pendingReviews = new Set();
    reviewChoice.addEventListener("change", async () => {
        const event = activeModalEvent;
        const verdict = reviewChoice.value;
        pendingReviews.add(event.id);
        reviewChoice.disabled = true;
        try {
            const response = await fetch(`${API_BASE_URL}/api/events/${event.id}/review`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ verdict })
            });
            if (!response.ok) throw new Error();
            event.verdict = verdict;
            if (activeModalEventId === event.id) reviewResult.textContent = "Оценка сохранена";
        } catch {
            if (activeModalEventId === event.id) {
                reviewChoice.value = event.verdict || "";
                reviewResult.textContent = "Не удалось сохранить. Попробуйте ещё раз.";
            }
        } finally {
            pendingReviews.delete(event.id);
            if (activeModalEventId === event.id) reviewChoice.disabled = false;
        }
    });

    function openModal(event) {
        document.getElementById("broadcast-feedback").textContent = "";
        activeModalEvent = event;
        activeModalEventId = event.id;
        document.getElementById("detection-review").hidden = !event.event_type?.endsWith(" Detected");
        reviewChoice.value = event.verdict || "";
        reviewChoice.disabled = pendingReviews.has(event.id);
        reviewResult.textContent = "";
        
        if (modalEventTitle) modalEventTitle.textContent = "Incident Event Details";
        if (modalStatus) modalStatus.textContent = event.status;
        if (modalTimestamp) modalTimestamp.textContent = event.timestamp;
        if (modalConfidence) modalConfidence.textContent = `${Math.round(event.confidence * 100)}%`;
        
        // Threat Details fields
        if (modalThreatType) modalThreatType.textContent = event.event_type;
        if (modalLocation) modalLocation.textContent = locationLabel();
        if (modalCameraId) modalCameraId.textContent = "CAM-01 (KREMLIN_PERIMETER)";
        
        let riskText = "Low";
        let riskColor = "var(--color-normal)";
        if (event.severity === "CRITICAL") {
            riskText = "Critical";
            riskColor = "var(--color-critical)";
        } else if (event.severity === "WARNING") {
            if (event.event_type === "Cell Phone") {
                riskText = "Medium";
                riskColor = "var(--color-warning)";
            } else {
                riskText = "High";
                riskColor = "var(--color-critical)";
            }
        }
        if (modalRiskLevel) {
            modalRiskLevel.textContent = riskText;
            modalRiskLevel.style.color = riskColor;
        }
        
        // Set snapshot image
        if (modalSnapshotImg && event.snapshot_path) {
            modalSnapshotImg.src = event.snapshot_path;
        }
        
        // Show AI recommendation module for critical/warning events
        if (event.severity === "CRITICAL" || event.severity === "WARNING") {
            safetyAlertModule.classList.remove("hidden");
            alertSentStatus.classList.add("hidden");
            
            // Set recommendation text
            if (recommendationText) {
                recommendationText.textContent = `Critical threat (${event.event_type}) detected. Recommended action: authorize sending a public safety warning via Telegram to the nearest devices and emergency responders. Warning radius: 500 m.`;
            }
            
            // Populate operator instructions
            if (operatorInstructionsList) {
                const instructions = DYNAMIC_INSTRUCTIONS[event.event_type] || DYNAMIC_INSTRUCTIONS["Person"];
                operatorInstructionsList.innerHTML = instructions.map(instr => `<li>${instr}</li>`).join('');
            }
            
            // Show operator instructions
            if (operatorInstructionsCard) {
                operatorInstructionsCard.classList.remove("hidden");
            }
        } else {
            safetyAlertModule.classList.add("hidden");
        }
        
        modal.classList.add("active");
    }

    function renderArchiveGrid() {
        const savedScroll = rememberScroll(archiveContainer);
        if (eventsList.length === 0) {
            archiveContainer.innerHTML = '<p class="empty-logs-message">No archived snapshots.</p>';
            return;
        }
        
        archiveContainer.innerHTML = eventsList.map(event => `
            <div class="archive-item" data-event-id="${event.id}">
                <img src="${event.snapshot_path}" alt="${event.event_type}" class="archive-thumb">
                <div class="archive-info">
                    <span class="archive-type">${event.event_type}</span>
                    <span class="archive-severity ${event.severity.toLowerCase()}">${event.severity}</span>
                </div>
            </div>
        `).join('');
        
        restoreScroll(archiveContainer, savedScroll);
        // Add click handlers
        document.querySelectorAll('.archive-item').forEach(item => {
            item.addEventListener('click', () => {
                const eventId = parseInt(item.dataset.eventId);
                const event = eventsList.find(e => e.id === eventId);
                if (event) {
                    openModal(event);
                }
            });
        });
    }

    function updateStatistics() {
        const total = eventsList.length;
        const critical = eventsList.filter(e => e.severity === "CRITICAL").length;
        const warning = eventsList.filter(e => e.severity === "WARNING").length;
        const normal = eventsList.filter(e => e.severity === "NORMAL").length;
        
        statTotal.textContent = total;
        statCritical.textContent = critical;
        statWarning.textContent = warning;
        statNormal.textContent = normal;
    }

    // Tactical Map Drawing canvas routines
    const canvas = document.getElementById("tactical-map");
    const ctx = canvas ? canvas.getContext("2d") : null;
    let radarAngle = 0;
    
    function resizeCanvas() {
        if (!canvas) return;
        const rect = canvas.parentNode.getBoundingClientRect();
        canvas.width = rect.width;
        canvas.height = rect.height;
    }
    
    if (canvas) {
        window.addEventListener("resize", resizeCanvas);
        resizeCanvas();
        
        // Tactical Map Animation Loop
        function animLoop() {
            radarAngle = (radarAngle + 0.008) % (2 * Math.PI);
            renderTacticalMap();
            requestAnimationFrame(animLoop);
        }
        animLoop();
    }
    
    function renderTacticalMap() {
        if (!ctx || !canvas) return;
        const w = canvas.width;
        const h = canvas.height;
        const cx = w / 2;
        const cy = h / 2;
        
        // Clean viewport with radar grid
        ctx.fillStyle = "#070a13";
        ctx.fillRect(0, 0, w, h);
        
        // Draw fine grid lines
        ctx.strokeStyle = "rgba(255, 255, 255, 0.015)";
        ctx.lineWidth = 1;
        const gridSize = 30;
        for (let x = 0; x < w; x += gridSize) {
            ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
        }
        for (let y = 0; y < h; y += gridSize) {
            ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
        }
        
        // Radar center crosshairs
        ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";
        ctx.beginPath(); ctx.moveTo(cx - 15, cy); ctx.lineTo(cx + 15, cy); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(cx, cy - 15); ctx.lineTo(cx, cy + 15); ctx.stroke();
        
        // Dynamic scale: 1000m takes up 82% of the shortest side radius
        const scale = (Math.min(w, h) / 2 * 0.82) / 1000;
        
        // Check if active incident requires alert mapping
        const activeEvent = eventsList.find(e => e.id == activeModalEventId);
        const isThreatActive = activeEvent && (activeEvent.severity === "CRITICAL" || activeEvent.severity === "WARNING");
        
        // Concentric target ranges
        const rings = [100, 250, 500, 1000];
        rings.forEach(r => {
            const rPx = r * scale;
            ctx.beginPath();
            ctx.arc(cx, cy, rPx, 0, 2 * Math.PI);
            ctx.strokeStyle = (isThreatActive && r === 500) ? "rgba(239, 68, 68, 0.3)" : "rgba(255, 255, 255, 0.04)";
            ctx.lineWidth = (isThreatActive && r === 500) ? 1.5 : 1;
            if (isThreatActive && r === 500) {
                ctx.setLineDash([4, 4]);
            } else {
                ctx.setLineDash([]);
            }
            ctx.stroke();
            ctx.setLineDash([]);
            
            // Labels
            ctx.fillStyle = (isThreatActive && r === 500) ? "rgba(239, 68, 68, 0.7)" : "rgba(255, 255, 255, 0.25)";
            ctx.font = "9px 'Orbitron', sans-serif";
            ctx.fillText(`${r}m`, cx + rPx + 4, cy + 3);
        });
        
        // Live sweep scanner line
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + Math.cos(radarAngle) * (1100 * scale), cy + Math.sin(radarAngle) * (1100 * scale));
        ctx.strokeStyle = "rgba(16, 185, 129, 0.06)";
        ctx.lineWidth = 1;
        ctx.stroke();
        
        // Only the measured device position is shown; subscriber positions are unknown.
        if (cameraLocation) {
            ctx.beginPath();
            ctx.arc(cx, cy, Math.max(4, Math.min(cameraLocation.accuracy, 1000) * scale), 0, 2*Math.PI);
            ctx.fillStyle = 'rgba(101,232,208,0.10)';
            ctx.fill();
            ctx.beginPath(); ctx.arc(cx, cy, 5, 0, 2*Math.PI);
            ctx.fillStyle = '#65e8d0'; ctx.fill();
            ctx.fillStyle = '#b7d6ce'; ctx.font = '12px Segoe UI';
            ctx.textAlign = 'center'; ctx.fillText('ВАШЕ УСТРОЙСТВО', cx, cy + 24);
            ctx.textAlign = 'left';
        } else {
            ctx.fillStyle = '#a6b4ca'; ctx.font = '12px Segoe UI';
            ctx.textAlign = 'center';
            ctx.fillText('Ожидаем геолокацию устройства', cx, cy + 24);
            ctx.textAlign = 'left';
        }
        mapRecipientsBadge.textContent = subscriberCount === null
            ? 'ПОДПИСЧИКИ: НЕТ СВЯЗИ' : `${subscriberCount} ПОДПИСЧИКОВ`;
    }
    // Events Chart
    const eventsChart = document.getElementById("events-chart");
    if (eventsChart) {
        const chartCtx = eventsChart.getContext("2d");
        
        function renderChart() {
            const w = eventsChart.width = eventsChart.offsetWidth;
            const h = eventsChart.height = eventsChart.offsetHeight;
            const padding = 40;
            
            chartCtx.fillStyle = "#111827";
            chartCtx.fillRect(0, 0, w, h);
            
            // Mock data (24 hours, 6-hour intervals)
            const data = [2, 5, 3, 8];
            const maxVal = Math.max(...data);
            const barWidth = (w - padding * 2) / data.length - 10;
            
            data.forEach((val, i) => {
                const barHeight = (val / maxVal) * (h - padding * 2);
                const x = padding + i * (barWidth + 10);
                const y = h - padding - barHeight;
                
                // Bar gradient
                const gradient = chartCtx.createLinearGradient(x, y, x, h - padding);
                gradient.addColorStop(0, "rgba(0, 240, 255, 0.8)");
                gradient.addColorStop(1, "rgba(6, 182, 212, 0.4)");
                
                chartCtx.fillStyle = gradient;
                chartCtx.fillRect(x, y, barWidth, barHeight);
                
                // Value label
                chartCtx.fillStyle = "#fff";
                chartCtx.font = "12px 'Orbitron', sans-serif";
                chartCtx.fillText(val, x + barWidth / 2 - 5, y - 10);
            });
            
            // Axes
            chartCtx.strokeStyle = "rgba(255, 255, 255, 0.1)";
            chartCtx.beginPath();
            chartCtx.moveTo(padding, padding);
            chartCtx.lineTo(padding, h - padding);
            chartCtx.lineTo(w - padding, h - padding);
            chartCtx.stroke();
            
            // Time labels
            chartCtx.fillStyle = "rgba(255, 255, 255, 0.5)";
            chartCtx.font = "10px 'Rajdhani', sans-serif";
            
            for (let i = 0; i < 24; i += 6) {
                const x = padding + i * barWidth + barWidth / 2;
                const hoursAgo = 23 - i;
                chartCtx.fillText(`${hoursAgo}h`, x, h - padding + 12);
            }
        }
        
        renderChart();
        window.addEventListener("resize", renderChart);
    }

    // SSE Event Stream
    const eventSource = new EventSource(`${API_BASE_URL}/api/stream_events`);
    
    eventSource.onmessage = (event) => {
        try {
            const newEvent = JSON.parse(event.data);
            
            // Add to events list
            eventsList.unshift(newEvent);
            
            // Limit to 50 events
            if (eventsList.length > 50) {
                eventsList = eventsList.slice(0, 50);
            }
            
            // Update UI
            eventCountBadge.textContent = `${eventsList.length} EVENTS`;
            renderLogs();
            if (!archiveContainer.classList.contains("hidden")) renderArchiveGrid();
            updateStatistics();
            
            // Update HUD based on severity
            if (newEvent.severity === "CRITICAL") {
                updateSystemHUD("CRITICAL");
            } else if (newEvent.severity === "WARNING" && globalStatusText.textContent !== "CRITICAL") {
                updateSystemHUD("WARNING");
            }
            
        } catch (e) {
            console.error("Error parsing SSE event:", e);
        }
    };

    // Start polling system status
    setInterval(pollSystemStatus, 2000);
    
    // Initial load
    pollSystemStatus();
    updateStatistics();
});
