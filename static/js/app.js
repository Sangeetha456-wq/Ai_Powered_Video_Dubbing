/**
 * BhashaDub AI - Frontend Interactive Scripts
 */

// Global state
let selectedFile = null;

// ==========================================
// 1. Dubbing Studio (Upload & Options)
// ==========================================
function initDubbingStudio() {
    const dropZone = document.getElementById("dropZone");
    const fileInput = document.getElementById("videoFileInput");
    const dropZonePrompt = document.getElementById("dropZonePrompt");
    const previewContainer = document.getElementById("videoPreviewContainer");
    const previewVideo = document.getElementById("videoPreview");
    const previewFileName = document.getElementById("previewFileName");
    const previewFileMeta = document.getElementById("previewFileMeta");
    const btnRemoveVideo = document.getElementById("btnRemoveVideo");
    const btnStartDubbing = document.getElementById("btnStartDubbing");
    const uploadAlert = document.getElementById("uploadAlert");
    const langCards = document.querySelectorAll(".lang-option-card");
    const selectedLangInput = document.getElementById("selectedLanguageInput");

    if (!dropZone) return;

    // Drag & Drop event listeners
    ["dragenter", "dragover"].forEach(eventName => {
        dropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropZone.classList.add("dragover");
        });
    });

    ["dragleave", "drop"].forEach(eventName => {
        dropZone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropZone.classList.remove("dragover");
        });
    });

    dropZone.addEventListener("drop", (e) => {
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFileSelection(files[0]);
        }
    });

    fileInput.addEventListener("change", (e) => {
        if (e.target.files.length > 0) {
            handleFileSelection(e.target.files[0]);
        }
    });

    // Language selection cards
    langCards.forEach(card => {
        card.addEventListener("click", () => {
            langCards.forEach(c => c.classList.remove("active"));
            card.classList.add("active");
            selectedLangInput.value = card.dataset.lang;
        });
    });

    // Remove video action
    btnRemoveVideo.addEventListener("click", () => {
        selectedFile = null;
        fileInput.value = "";
        previewVideo.src = "";
        previewContainer.classList.add("d-none");
        dropZonePrompt.classList.remove("d-none");
        btnStartDubbing.disabled = true;
        uploadAlert.classList.add("d-none");
    });

    function handleFileSelection(file) {
        uploadAlert.classList.add("d-none");
        const validExtensions = ["mp4", "mkv", "avi", "mov", "webm"];
        const ext = file.name.split(".").pop().toLowerCase();

        if (!validExtensions.includes(ext)) {
            uploadAlert.textContent = `Unsupported video format '.${ext}'. Please choose an MP4, AVI, MKV, MOV, or WEBM file.`;
            uploadAlert.classList.remove("d-none");
            return;
        }

        const maxBytes = 250 * 1024 * 1024;
        if (file.size > maxBytes) {
            uploadAlert.textContent = `File size (${(file.size / (1024 * 1024)).toFixed(1)} MB) exceeds maximum permitted limit (250 MB).`;
            uploadAlert.classList.remove("d-none");
            return;
        }

        if (file.size === 0) {
            uploadAlert.textContent = "The selected video file is empty.";
            uploadAlert.classList.remove("d-none");
            return;
        }

        selectedFile = file;
        previewFileName.textContent = file.name;
        const sizeMb = (file.size / (1024 * 1024)).toFixed(2);
        
        // Generate blob URL for instant preview
        const blobUrl = URL.createObjectURL(file);
        previewVideo.src = blobUrl;

        previewVideo.onloadedmetadata = () => {
            const dur = previewVideo.duration ? previewVideo.duration.toFixed(1) + "s" : "Unknown";
            previewFileMeta.textContent = `Size: ${sizeMb} MB | Duration: ${dur} | Resolution: ${previewVideo.videoWidth}x${previewVideo.videoHeight}`;
        };

        dropZonePrompt.classList.add("d-none");
        previewContainer.classList.remove("d-none");
        btnStartDubbing.disabled = false;
    }

    // Start Dubbing Submission
    btnStartDubbing.addEventListener("click", async () => {
        if (!selectedFile) return;

        btnStartDubbing.disabled = true;
        btnStartDubbing.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>Uploading Video...`;

        const formData = new FormData();
        formData.append("video", selectedFile);
        formData.append("target_language", selectedLangInput.value);
        
        const lipSyncCheck = document.getElementById("lipSyncSwitch");
        if (lipSyncCheck && lipSyncCheck.checked) {
            formData.append("enable_lip_sync", "1");
        }

        const pauseReviewCheck = document.getElementById("pauseReviewSwitch");
        if (pauseReviewCheck) {
            formData.append("pause_for_review", pauseReviewCheck.checked ? "1" : "0");
        }

        try {
            // 1. Upload Video
            const uploadRes = await fetch("/api/upload", {
                method: "POST",
                body: formData
            });
            const uploadData = await uploadRes.json();

            if (!uploadData.success) {
                throw new Error(uploadData.error || "Upload failed");
            }

            const jobId = uploadData.job_id;

            // 2. Start Dubbing Pipeline
            btnStartDubbing.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>Initiating Pipeline...`;
            const startRes = await fetch("/api/dubbing/start", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ job_id: jobId })
            });
            const startData = await startRes.json();

            if (!startData.success) {
                throw new Error(startData.error || "Failed to start dubbing pipeline");
            }

            // Redirect to real-time processing page
            window.location.href = `/processing/${jobId}`;

        } catch (err) {
            console.error("Dubbing submission error:", err);
            uploadAlert.textContent = err.message;
            uploadAlert.classList.remove("d-none");
            btnStartDubbing.disabled = false;
            btnStartDubbing.innerHTML = `<i class="bi bi-play-circle-fill me-2"></i> Start Dubbing`;
        }
    });
}

// ==========================================
// 2. Real-time Processing (SSE Stream)
// ==========================================
function initProcessingStream(jobId) {
    const progressBar = document.getElementById("mainProgressBar");
    const progressText = document.getElementById("progressPercentage");
    const terminalLogs = document.getElementById("terminalLogs");
    const completionBanner = document.getElementById("completionBanner");
    const errorBanner = document.getElementById("errorBanner");
    const errorMessageText = document.getElementById("errorMessageText");
    const connectionBadge = document.getElementById("connectionBadge");
    const btnCancelJob = document.getElementById("btnCancelJob");

    const stageMapping = {
        "Upload received": 1,
        "Extracting audio": 2,
        "Transcribing English speech": 3,
        "Translating text": 4,
        "Generating regional speech": 5,
        "Synchronizing audio": 6,
        "Creating final video": 7,
        "Completed": 8
    };

    function appendLog(msg, type = "info") {
        if (!terminalLogs) return;
        const line = document.createElement("div");
        const timeStr = new Date().toLocaleTimeString();
        if (type === "error") {
            line.className = "text-danger";
            line.textContent = `[${timeStr}] [ERROR] ${msg}`;
        } else if (type === "success") {
            line.className = "text-success";
            line.textContent = `[${timeStr}] [SUCCESS] ${msg}`;
        } else {
            line.className = "text-secondary";
            line.textContent = `[${timeStr}] ${msg}`;
        }
        terminalLogs.appendChild(line);
        terminalLogs.scrollTop = terminalLogs.scrollHeight;
    }

    function updateStageUI(stageName, progressVal) {
        if (progressVal !== undefined && progressBar && progressText) {
            progressBar.style.width = `${progressVal}%`;
            progressBar.setAttribute("aria-valuenow", progressVal);
            progressText.textContent = `${progressVal}%`;
        }

        const currentStepNum = stageMapping[stageName] || 1;

        for (let i = 1; i <= 8; i++) {
            const stepEl = document.getElementById(`step-${i}`);
            if (!stepEl) continue;

            const statusIcon = stepEl.querySelector(".step-status i");

            if (i < currentStepNum) {
                stepEl.className = "step-item completed";
                if (statusIcon) statusIcon.className = "bi bi-check-circle-fill";
            } else if (i === currentStepNum) {
                if (stageName === "Completed") {
                    stepEl.className = "step-item completed";
                    if (statusIcon) statusIcon.className = "bi bi-check-circle-fill";
                } else {
                    stepEl.className = "step-item active";
                    if (statusIcon) statusIcon.className = "bi bi-arrow-repeat spin-slow";
                }
            } else {
                stepEl.className = "step-item pending";
                if (statusIcon) statusIcon.className = "bi bi-circle";
            }
        }
    }

    // Connect to Server-Sent Events (SSE)
    const eventSource = new EventSource(`/api/dubbing/stream/${jobId}`);

    eventSource.onopen = () => {
        if (connectionBadge) {
            connectionBadge.className = "badge bg-success-subtle text-success border border-success-subtle";
            connectionBadge.innerHTML = `<i class="bi bi-wifi me-1"></i> Connected (Live)`;
        }
    };

    // Elements for Translation Review Step
    const reviewSection = document.getElementById("reviewSection");
    const reviewAlert = document.getElementById("reviewAlert");
    const reviewSegmentsContainer = document.getElementById("reviewSegmentsContainer");

    function renderReviewSegments(segments) {
        if (!reviewSegmentsContainer) return;
        reviewSegmentsContainer.innerHTML = "";
        segments.forEach((seg, idx) => {
            const isFemale = (seg.gender || "").toLowerCase() === "female";
            const badgeClass = isFemale ? "bg-danger-subtle text-danger border border-danger-subtle" : "bg-primary-subtle text-primary border border-primary-subtle";
            const card = document.createElement("div");
            card.className = "card bg-black bg-opacity-50 border border-secondary-subtle p-3 segment-review-card";
            card.dataset.segmentId = seg.id;
            card.innerHTML = `
                <div class="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-2">
                    <div class="d-flex align-items-center gap-2">
                        <span class="badge bg-secondary-subtle text-light font-monospace text-xs">Segment #${idx + 1}</span>
                        <span class="badge ${badgeClass} text-xs">
                            <i class="bi bi-person me-1"></i>${seg.speaker || 'SPEAKER_01'} [${(seg.gender || 'male').toUpperCase()} VOICE]
                        </span>
                    </div>
                    <div class="d-flex align-items-center gap-3">
                        <select class="form-select form-select-sm bg-dark border-secondary-subtle text-light segment-gender" style="width: auto; font-size: 0.75rem; padding: 2px 24px 2px 8px;">
                            <option value="male" ${!isFemale ? 'selected' : ''}>Male Voice</option>
                            <option value="female" ${isFemale ? 'selected' : ''}>Female Voice</option>
                        </select>
                        <span class="text-secondary font-monospace text-xs">
                            <i class="bi bi-clock me-1"></i> ${(seg.start_time || 0).toFixed(2)}s &rarr; ${(seg.end_time || 0).toFixed(2)}s
                        </span>
                    </div>
                </div>
                <div class="row g-3">
                    <div class="col-md-6">
                        <label class="form-label text-secondary text-xs fw-semibold mb-1">
                            <i class="bi bi-chat-left-text text-primary me-1"></i> SOURCE ENGLISH (FAITHFUL TRANSCRIPTION)
                        </label>
                        <textarea class="form-control form-control-sm bg-dark border-secondary-subtle text-light segment-source" rows="2">${seg.source_text || ""}</textarea>
                    </div>
                    <div class="col-md-6">
                        <label class="form-label text-secondary text-xs fw-semibold mb-1">
                            <i class="bi bi-translate text-success me-1"></i> REGIONAL TRANSLATION (TARGET)
                        </label>
                        <textarea class="form-control form-control-sm bg-dark border-secondary-subtle text-light segment-translated" rows="2">${seg.translated_text || ""}</textarea>
                    </div>
                </div>
            `;
            reviewSegmentsContainer.appendChild(card);
        });
    }

    async function loadAndShowReview() {
        if (reviewSection) {
            reviewSection.classList.remove("d-none");
            reviewSection.scrollIntoView({ behavior: "smooth", block: "start" });
        }

        // Stepper: highlight step 4 as paused for review
        const step4 = document.getElementById("step-4");
        if (step4) {
            step4.className = "step-item active";
            const icon = step4.querySelector(".step-status i");
            if (icon) icon.className = "bi bi-pause-circle-fill text-warning";
        }

        // Fetch segments if none are loaded
        const existingCards = document.querySelectorAll(".segment-review-card");
        if (existingCards.length === 0 && reviewSegmentsContainer) {
            try {
                const res = await fetch(`/api/dubbing/transcript/${jobId}`);
                const data = await res.json();
                if (data.success && data.segments) {
                    renderReviewSegments(data.segments);
                }
            } catch (err) {
                console.error("Failed to load review segments:", err);
            }
        }
    }

    async function handleGenerateAudio(e) {
        const btn = e.currentTarget;
        const allGenBtns = document.querySelectorAll(".btn-generate-audio");
        allGenBtns.forEach(b => {
            b.disabled = true;
            b.innerHTML = `<span class="spinner-border spinner-border-sm me-2"></span>Synthesizing Regional Voice...`;
        });

        // Collect any manual changes made to segments
        const cards = document.querySelectorAll(".segment-review-card");
        const segments = [];
        cards.forEach(c => {
            const segId = c.dataset.segmentId;
            const src = c.querySelector(".segment-source").value;
            const trans = c.querySelector(".segment-translated").value;
            const genderEl = c.querySelector(".segment-gender");
            const gender = genderEl ? genderEl.value : "male";
            segments.push({ id: segId, source_text: src, translated_text: trans, gender: gender });
        });

        try {
            const res = await fetch(`/api/dubbing/generate-audio/${jobId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ segments })
            });
            const data = await res.json();
            if (!data.success) {
                throw new Error(data.error || "Failed to trigger speech synthesis.");
            }

            if (reviewAlert) {
                reviewAlert.className = "alert alert-success py-2 text-sm mb-3";
                reviewAlert.textContent = "Translation verified! Regional TTS speech synthesis in progress...";
                reviewAlert.classList.remove("d-none");
            }
            appendLog("User verified translation. Regional speech synthesis triggered.", "success");

            // Collapse review section after brief confirmation
            setTimeout(() => {
                if (reviewSection) {
                    reviewSection.classList.add("d-none");
                }
            }, 1200);

            // Update stepper to stage 5
            updateStageUI("Generating regional speech", 70);

        } catch (err) {
            console.error("Generate audio error:", err);
            if (reviewAlert) {
                reviewAlert.className = "alert alert-danger py-2 text-sm mb-3";
                reviewAlert.textContent = err.message;
                reviewAlert.classList.remove("d-none");
            }
            allGenBtns.forEach(b => {
                b.disabled = false;
                b.innerHTML = `<i class="bi bi-soundwave me-2"></i> Generate Dubbed Audio`;
            });
        }
    }

    // Attach click listeners to generate-audio buttons in processing view
    document.querySelectorAll(".btn-generate-audio").forEach(btn => {
        btn.addEventListener("click", handleGenerateAudio);
    });

    eventSource.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.message) {
                appendLog(data.message, data.status === "failed" ? "error" : (data.status === "completed" ? "success" : "info"));
            }

            if (data.stage) {
                updateStageUI(data.stage, data.progress);
            }

            // Update Real-Time Quality Checklist
            if (data.data) {
                const ed = data.data;
                if (ed.total_segments) {
                    const badge = document.getElementById("chkTotalBadge");
                    if (badge) badge.textContent = `${ed.total_segments} Segments`;
                }
                if (ed.transcribed_count !== undefined) {
                    const el = document.getElementById("chkTranscribed");
                    if (el) el.innerHTML = `<span class="text-success"><i class="bi bi-check-circle-fill me-1"></i>${ed.transcribed_count}/${ed.total_segments || ed.transcribed_count} Detected</span>`;
                }
                if (ed.diarization) {
                    const d = ed.diarization;
                    const el = document.getElementById("chkDiarization");
                    if (el) el.innerHTML = `<span class="text-warning"><i class="bi bi-check-circle-fill me-1"></i>${d.speaker_count} Spk (M:${d.male_count}, F:${d.female_count})</span>`;
                }
                if (ed.translated_count !== undefined) {
                    const el = document.getElementById("chkTranslated");
                    if (el) el.innerHTML = `<span class="text-success"><i class="bi bi-check-circle-fill me-1"></i>${ed.translated_count}/${ed.total_segments || ed.translated_count} Faithful</span>`;
                }
                if (ed.tts_count !== undefined) {
                    const el = document.getElementById("chkTTS");
                    if (el) el.innerHTML = `<span class="text-primary"><i class="bi bi-check-circle-fill me-1"></i>${ed.tts_count}/${ed.total_segments || ed.tts_count} Generated</span>`;
                }
                if (ed.synchronized) {
                    const el = document.getElementById("chkSync");
                    if (el) el.innerHTML = `<span class="text-info"><i class="bi bi-check-circle-fill me-1"></i>Zero Bleed Aligned</span>`;
                }
                if (ed.lip_sync_completed) {
                    const el = document.getElementById("chkLipSync");
                    if (el) el.innerHTML = `<span class="text-danger"><i class="bi bi-check-circle-fill me-1"></i>Modulated</span>`;
                }
            }

            if (data.status === "awaiting_review") {
                loadAndShowReview();
            } else if (data.status === "completed") {
                eventSource.close();
                if (reviewSection) reviewSection.classList.add("d-none");
                if (completionBanner) completionBanner.classList.remove("d-none");
                // Automatic redirect to results after 1.5 seconds
                setTimeout(() => {
                    window.location.href = `/result/${jobId}`;
                }, 1500);
            } else if (data.status === "failed") {
                eventSource.close();
                if (errorBanner) {
                    errorBanner.classList.remove("d-none");
                    if (errorMessageText) errorMessageText.textContent = data.message || "Pipeline execution failed.";
                }
            } else if (data.status === "cancelled") {
                eventSource.close();
                appendLog("Job cancelled by user.", "error");
            }
        } catch (e) {
            console.error("Error parsing SSE event:", e);
        }
    };

    eventSource.onerror = () => {
        if (connectionBadge) {
            connectionBadge.className = "badge bg-warning-subtle text-warning border border-warning-subtle";
            connectionBadge.innerHTML = `<i class="bi bi-arrow-clockwise me-1"></i> Reconnecting...`;
        }
    };

    // Cancel Job
    if (btnCancelJob) {
        btnCancelJob.addEventListener("click", async () => {
            if (confirm("Are you sure you want to cancel this dubbing job?")) {
                await fetch(`/api/dubbing/cancel/${jobId}`, { method: "POST" });
                appendLog("Cancelling job...", "error");
            }
        });
    }
}

// ==========================================
// 3. Transcript Editor
// ==========================================
function initTranscriptEditor(jobId) {
    const btnSave = document.getElementById("btnSaveTranscripts");
    const btnSaveBottom = document.getElementById("btnSaveTranscriptsBottom");
    const btnRedub = document.getElementById("btnRedubVideo");
    const genAudioBtns = document.querySelectorAll(".btn-generate-audio-action");
    const alertBox = document.getElementById("editorAlert");

    function collectSegments() {
        const cards = document.querySelectorAll(".segment-card");
        const segments = [];
        cards.forEach(card => {
            const segId = card.dataset.segmentId;
            const src = card.querySelector(".segment-source").value;
            const trans = card.querySelector(".segment-translated").value;
            const genderEl = card.querySelector(".segment-gender");
            const gender = genderEl ? genderEl.value : "male";
            segments.push({
                id: segId,
                source_text: src,
                translated_text: trans,
                gender: gender
            });
        });
        return segments;
    }

    async function saveChanges() {
        const segments = collectSegments();
        try {
            const res = await fetch(`/api/dubbing/transcript/${jobId}`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ segments })
            });
            const data = await res.json();
            if (data.success) {
                alertBox.className = "alert alert-success py-2 text-sm mb-4";
                alertBox.textContent = "Transcript changes saved successfully.";
                alertBox.classList.remove("d-none");
                setTimeout(() => alertBox.classList.add("d-none"), 3000);
                return true;
            }
        } catch (err) {
            alertBox.className = "alert alert-danger py-2 text-sm mb-4";
            alertBox.textContent = "Failed to save transcript changes.";
            alertBox.classList.remove("d-none");
            return false;
        }
    }

    if (btnSave) {
        btnSave.addEventListener("click", saveChanges);
    }
    if (btnSaveBottom) {
        btnSaveBottom.addEventListener("click", saveChanges);
    }

    // "Generate Dubbed Audio" action
    genAudioBtns.forEach(btn => {
        btn.addEventListener("click", async () => {
            const segments = collectSegments();
            btn.disabled = true;
            btn.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>Launching Audio Synthesis...`;

            try {
                const res = await fetch(`/api/dubbing/generate-audio/${jobId}`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ segments })
                });
                const data = await res.json();
                if (data.success) {
                    window.location.href = `/processing/${jobId}`;
                } else {
                    throw new Error(data.error || "Failed to trigger audio generation.");
                }
            } catch (err) {
                alertBox.className = "alert alert-danger py-2 text-sm mb-4";
                alertBox.textContent = err.message;
                alertBox.classList.remove("d-none");
                btn.disabled = false;
                btn.innerHTML = `<i class="bi bi-soundwave me-1"></i> Generate Dubbed Audio`;
            }
        });
    });

    if (btnRedub) {
        btnRedub.addEventListener("click", async () => {
            await saveChanges();
            btnRedub.disabled = true;
            btnRedub.innerHTML = `<span class="spinner-border spinner-border-sm me-1"></span>Launching Re-Dub...`;
            
            try {
                const res = await fetch(`/api/dubbing/redub/${jobId}`, { method: "POST" });
                const data = await res.json();
                if (data.success) {
                    window.location.href = `/processing/${jobId}`;
                } else {
                    throw new Error(data.error || "Failed to start re-dubbing");
                }
            } catch (err) {
                alertBox.className = "alert alert-danger py-2 text-sm mb-4";
                alertBox.textContent = err.message;
                alertBox.classList.remove("d-none");
                btnRedub.disabled = false;
                btnRedub.innerHTML = `<i class="bi bi-arrow-repeat me-1"></i> Save & Re-Dub Video`;
            }
        });
    }
}

// ==========================================
// 4. Result View (Synchronized Players)
// ==========================================
function initResultView() {
    const origVideo = document.getElementById("originalVideoPlayer");
    const dubbedVideo = document.getElementById("dubbedVideoPlayer");
    const btnSyncPlay = document.getElementById("btnSyncPlay");

    if (btnSyncPlay && origVideo && dubbedVideo) {
        btnSyncPlay.addEventListener("click", () => {
            if (origVideo.paused) {
                origVideo.currentTime = dubbedVideo.currentTime;
                origVideo.play();
                dubbedVideo.play();
                btnSyncPlay.innerHTML = `<i class="bi bi-pause-btn me-1"></i> Pause Both`;
            } else {
                origVideo.pause();
                dubbedVideo.pause();
                btnSyncPlay.innerHTML = `<i class="bi bi-play-btn me-1"></i> Sync Play Both`;
            }
        });
    }
}
