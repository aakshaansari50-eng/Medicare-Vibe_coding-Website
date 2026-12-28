/* ==========================================================================
   MediCare – Minimal JavaScript Helpers
   Used only where necessary: sidebar toggle, booking slots, prescription rows,
   and optional FAQ assistant chat.
   ========================================================================== */

document.addEventListener('DOMContentLoaded', function () {
    // 1. Mobile sidebar toggle for dashboard layouts
    const sidebar = document.getElementById('mcSidebar');
    const sidebarToggle = document.getElementById('mcSidebarToggle');
    const sidebarOverlay = document.getElementById('mcSidebarOverlay');

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('open');
        if (sidebarOverlay) sidebarOverlay.classList.remove('open');
    }

    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener('click', function () {
            sidebar.classList.toggle('open');
            if (sidebarOverlay) sidebarOverlay.classList.toggle('open');
        });
    }
    if (sidebarOverlay) {
        sidebarOverlay.addEventListener('click', closeSidebar);
    }

    // 2. Auto-dismiss non-error flash alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert-auto-dismiss');
    alerts.forEach(function (alertEl) {
        setTimeout(function () {
            const bsAlert = bootstrap.Alert.getOrCreateInstance(alertEl);
            if (bsAlert) bsAlert.close();
        }, 5000);
    });

    // 3. Appointment Booking: filter doctors & load available slots
    const deptSelect = document.getElementById('id_department');
    const doctorSelect = document.getElementById('id_doctor');
    const dateInput = document.getElementById('id_appointment_date');
    const timeHiddenInput = document.getElementById('id_appointment_time');
    const slotContainer = document.getElementById('slotContainer');
    const slotMessage = document.getElementById('slotMessage');
    const bookingConfig = document.getElementById('bookingConfig');

    if (bookingConfig && doctorSelect && dateInput && slotContainer) {
        const doctorsUrl = bookingConfig.dataset.doctorsUrl;
        const slotsUrl = bookingConfig.dataset.slotsUrl;

        function loadSlots() {
            const doctorId = doctorSelect.value;
            const dateVal = dateInput.value;
            timeHiddenInput.value = '';
            slotContainer.innerHTML = '';

            if (!doctorId || !dateVal) {
                slotMessage.textContent = 'Select a doctor and date to view available time slots.';
                slotMessage.className = 'text-muted small';
                return;
            }

            slotMessage.textContent = 'Checking available slots...';
            slotMessage.className = 'text-primary small';

            fetch(`${slotsUrl}?doctor=${encodeURIComponent(doctorId)}&date=${encodeURIComponent(dateVal)}`)
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    slotContainer.innerHTML = '';
                    if (!data.slots || data.slots.length === 0) {
                        slotMessage.textContent = data.message || 'No slots available for this date.';
                        slotMessage.className = 'text-danger small fw-semibold';
                        return;
                    }
                    slotMessage.textContent = 'Click a time slot below to select it:';
                    slotMessage.className = 'text-success small fw-semibold mb-2';

                    data.slots.forEach(function (slot) {
                        const btn = document.createElement('button');
                        btn.type = 'button';
                        btn.className = 'mc-slot-btn';
                        btn.textContent = slot.label;
                        btn.dataset.value = slot.value;
                        btn.addEventListener('click', function () {
                            slotContainer.querySelectorAll('.mc-slot-btn').forEach(function (b) {
                                b.classList.remove('selected');
                            });
                            btn.classList.add('selected');
                            timeHiddenInput.value = slot.value;
                        });
                        slotContainer.appendChild(btn);
                    });
                })
                .catch(function () {
                    slotMessage.textContent = 'Unable to load time slots right now.';
                    slotMessage.className = 'text-danger small';
                });
        }

        if (deptSelect) {
            deptSelect.addEventListener('change', function () {
                const deptId = deptSelect.value;
                const previousDoctor = doctorSelect.value;
                fetch(`${doctorsUrl}?department=${encodeURIComponent(deptId)}`)
                    .then(function (res) { return res.json(); })
                    .then(function (data) {
                        doctorSelect.innerHTML = '<option value="">---------</option>';
                        (data.doctors || []).forEach(function (doc) {
                            const opt = document.createElement('option');
                            opt.value = doc.id;
                            opt.textContent = `${doc.name} - ${doc.specialization}`;
                            if (String(doc.id) === String(previousDoctor)) {
                                opt.selected = true;
                            }
                            doctorSelect.appendChild(opt);
                        });
                        loadSlots();
                    });
            });
        }

        doctorSelect.addEventListener('change', loadSlots);
        dateInput.addEventListener('change', loadSlots);

        if (doctorSelect.value && dateInput.value) {
            loadSlots();
        }
    }

    // 4. Add/Remove Medicine rows in Doctor Prescription page
    const addMedicineBtn = document.getElementById('addMedicineRow');
    const medicineRows = document.getElementById('medicineRows');

    if (addMedicineBtn && medicineRows) {
        addMedicineBtn.addEventListener('click', function () {
            const firstRow = medicineRows.querySelector('.medicine-row');
            if (!firstRow) return;
            const clone = firstRow.cloneNode(true);
            clone.querySelectorAll('input').forEach(function (inp) { inp.value = ''; });
            medicineRows.appendChild(clone);
        });

        medicineRows.addEventListener('click', function (e) {
            const removeBtn = e.target.closest('.remove-medicine-row');
            if (!removeBtn) return;
            const allRows = medicineRows.querySelectorAll('.medicine-row');
            if (allRows.length > 1) {
                removeBtn.closest('.medicine-row').remove();
            } else {
                allRows[0].querySelectorAll('input').forEach(function (inp) { inp.value = ''; });
            }
        });
    }

    // 5. Optional AI Healthcare FAQ Assistant widget
    const faqToggle = document.getElementById('mcFaqToggle');
    const faqPanel = document.getElementById('mcFaqPanel');
    const faqClose = document.getElementById('mcFaqClose');
    const faqForm = document.getElementById('mcFaqForm');
    const faqInput = document.getElementById('mcFaqInput');
    const faqMessages = document.getElementById('mcFaqMessages');

    function appendMessage(text, sender) {
        if (!faqMessages) return;
        const bubble = document.createElement('div');
        bubble.className = 'mc-chat-bubble ' + (sender === 'user' ? 'mc-chat-user' : 'mc-chat-bot');
        bubble.textContent = text;
        faqMessages.appendChild(bubble);
        faqMessages.scrollTop = faqMessages.scrollHeight;
    }

    if (faqToggle && faqPanel) {
        faqToggle.addEventListener('click', function () {
            faqPanel.classList.toggle('open');
        });
    }
    if (faqClose && faqPanel) {
        faqClose.addEventListener('click', function () {
            faqPanel.classList.remove('open');
        });
    }
    if (faqForm && faqInput) {
        faqForm.addEventListener('submit', function (e) {
            e.preventDefault();
            const question = faqInput.value.trim();
            if (!question) return;

            appendMessage(question, 'user');
            faqInput.value = '';

            const apiUrl = faqForm.dataset.apiUrl;
            const csrfToken = faqForm.dataset.csrf;

            fetch(apiUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrfToken,
                },
                body: JSON.stringify({ question: question }),
            })
                .then(function (res) { return res.json(); })
                .then(function (data) {
                    appendMessage(data.reply || 'Sorry, I could not answer that right now.', 'bot');
                })
                .catch(function () {
                    appendMessage('Unable to reach the assistant right now. Please try again.', 'bot');
                });
        });
    }
});
