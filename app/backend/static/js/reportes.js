'use strict';

let currentYear, currentWeek;
let selectedEvent = null;
let dailyChart, weeklyChart;
let calendarEvents = {};

document.addEventListener('DOMContentLoaded', () => {
    document.querySelector('[data-theme-icon]')?.addEventListener('click', () => EPP.theme.toggle());
    document.getElementById('btnExport')?.addEventListener('click', exportReport);
    document.getElementById('btnWeekPrev')?.addEventListener('click', () => changeWeek(-1));
    document.getElementById('btnWeekNext')?.addEventListener('click', () => changeWeek(1));
    document.getElementById('btnWeekToday')?.addEventListener('click', loadCurrentWeek);
    document.getElementById('btnClosePanel')?.addEventListener('click', deselectClass);
    loadCurrentWeek();
});

function getISOWeek(date) {
    const tmp = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
    const dayNum = tmp.getUTCDay() || 7;
    tmp.setUTCDate(tmp.getUTCDate() + 4 - dayNum);
    const yearStart = new Date(Date.UTC(tmp.getUTCFullYear(), 0, 1));
    return {
        year: tmp.getUTCFullYear(),
        week: Math.ceil((((tmp - yearStart) / 86400000) + 1) / 7)
    };
}

async function loadCurrentWeek() {
    try {
        const today = new Date();
        const iso = getISOWeek(today);
        currentYear = iso.year;
        currentWeek = iso.week;
        await loadWeekData(currentYear, currentWeek);
    } catch (e) {
        console.error('Error loading week:', e);
        EPP.toast('err', 'Error al cargar calendario');
    }
}

async function changeWeek(dir) {
    currentWeek += dir;
    if (currentWeek > 52) {
        currentWeek = 1;
        currentYear++;
    }
    if (currentWeek < 1) {
        currentWeek = 52;
        currentYear--;
    }
    deselectClass(true);
    await loadWeekData(currentYear, currentWeek);
}

async function loadWeekData(year, week) {
    currentYear = year;
    currentWeek = week;
    EPP.setText('weekLabel', `Semana ${week} • ${year}`);
    EPP.setHTML('classesList', '<div class="text-center" style="color:var(--text3);padding:20px;"><span class="loading"></span> Cargando...</div>');
    EPP.setText('syncBadge', 'Sincronizando');

    try {
        const [calRes, summaryRes] = await Promise.all([
            EPP.apiFetch(`/api/calendar/week-data?year=${year}&week=${week}`),
            EPP.apiFetch(`/api/reports/week-summary?year=${year}&week=${week}`)
        ]);

        if (calRes.success) {
            calendarEvents = calRes.days || {};
            renderClassesList(calendarEvents);
        }

        if (summaryRes.success) {
            updateWeekSummary(summaryRes);
        }

        EPP.setText('syncBadge', 'Sincronizado');
    } catch (e) {
        console.error('Error:', e);
        EPP.setHTML('classesList', '<div class="text-center" style="color:var(--text3);padding:20px;">Error al cargar datos</div>');
        EPP.setText('syncBadge', 'Error');
        EPP.toast('err', 'Error al cargar datos del calendario');
    }
}

function renderClassesList(days) {
    const container = document.getElementById('classesList');
    let html = '';
    let hasEvents = false;
    const sortedDays = Object.entries(days).sort((a, b) => a[0].localeCompare(b[0]));
    
    for (const [dateStr, day] of sortedDays) {
        if (!day.events?.length) continue;
        hasEvents = true;

        html += `<div class="day-section">
            <div class="day-header">
                <i class="bi bi-calendar-day me-2"></i>${day.day_name} ${day.date}
            </div>`;

        day.events.forEach(evt => {
            const title = evt.practice_name || evt.summary || 'Sin título';
            const teacher = evt.teacher || 'Docente no asignado';
            const career = evt.career || 'Carrera no especificada';
            const calName = evt.calendar_name || 'Laboratorio';
            const startTime = evt.start_time || '--:--';
            const endTime = evt.end_time || '--:--';

            const safeTitle = title.replace(/'/g, "\\'");
            const safeTeacher = teacher.replace(/'/g, "\\'");
            const safeCareer = career.replace(/'/g, "\\'");
            const safeCalName = calName.replace(/'/g, "\\'");

            const eventId = `${dateStr}|${startTime}|${endTime}|${safeTitle}`;
            const activeClass = selectedEvent && selectedEvent._id === eventId ? ' active' : '';

            html += `
                <div class="class-card${activeClass}" data-event-id="${eventId}" onclick="selectEvent('${dateStr}','${startTime}','${endTime}','${safeTitle}','${safeTeacher}','${safeCareer}','${safeCalName}', this)">
                    <div class="class-title">
                        <i class="bi bi-book me-2" style="color:var(--blue);"></i>${title}
                    </div>
                    <div class="class-meta">
                        <i class="bi bi-person me-1"></i>${teacher} · 
                        <i class="bi bi-clock me-1"></i>${startTime} - ${endTime}
                    </div>
                    <div class="class-meta" style="margin-top:4px; opacity:0.8;">
                        <i class="bi bi-mortarboard me-1"></i>${career}
                    </div>
                </div>
            `;
        });
        html += '</div>';
    }

    container.innerHTML = hasEvents ? html : '<div class="text-center" style="color:var(--text3);padding:20px;">No hay clases esta semana</div>';
}

function selectEvent(date, start, end, practice, teacher, career, calendarName, element) {
    const eventId = element.dataset.eventId;
    if (selectedEvent && selectedEvent._id === eventId) {
        deselectClass();
        return;
    }

    document.querySelectorAll('.class-card').forEach(card => card.classList.remove('active'));
    element.classList.add('active');

    selectedEvent = { 
        date, start, end, practice, teacher, career, calendarName,
        _id: eventId 
    };

    const classPanel = document.getElementById('classPanel');
    if (classPanel) {
        classPanel.style.display = 'block';
    }

    EPP.setText('infoPractice', practice);
    EPP.setText('infoTeacher', teacher);
    EPP.setText('infoCareer', career);
    EPP.setText('infoSchedule', `${start} - ${end}`);
    EPP.setText('infoCalendar', calendarName);

    loadEventData(date, start, end);
}

function deselectClass(silent = false) {
    document.querySelectorAll('.class-card').forEach(card => card.classList.remove('active'));
    selectedEvent = null;

    const classPanel = document.getElementById('classPanel');
    if (classPanel) {
        classPanel.style.display = 'none';
    }

    if (!silent) {
        EPP.apiFetch(`/api/reports/week-summary?year=${currentYear}&week=${currentWeek}`)
            .then(res => {
                if (res.success) updateWeekSummary(res);
            })
            .catch(() => {});
    }
}

async function loadEventData(date, start, end) {
    try {
        const res = await EPP.apiFetch(`/api/reports/event-detail?date=${date}&start_time=${start}&end_time=${end}`);
        if (res.success) {
            const s = res.event_stats;
            EPP.setText('statDetections', s.total_detections || 0);
            EPP.setText('statCompliance', s.correct_compliance || 0);
            EPP.setText('statAlerts', s.total_alerts || 0);
            EPP.setText('statViolations', s.violations || 0);
            renderComplianceBars(s.compliance || {});
            renderIncidentsTable(s, selectedEvent);
            renderDailyChart(s.hourly_data || []);
            EPP.toast('ok', 'Datos cargados');
        }
    } catch (e) {
        console.error('Error loading event:', e);
        EPP.toast('err', 'Error al cargar datos');
    }
}

function updateWeekSummary(data) {
    EPP.setText('statDetections', data.total_detections || 0);
    EPP.setText('statCompliance', (data.total_detections - data.total_violations) || 0);
    EPP.setText('statAlerts', data.total_alerts || 0);
    EPP.setText('statViolations', data.total_violations || 0);
    renderComplianceBars(data.compliance || {});
    renderWeeklyChart();
}

function renderComplianceBars(compliance) {
    const container = document.getElementById('complianceList');
    if (!container) {
        console.error('No se encontró complianceList');
        return;
    }
    
    const items = [
        { key: 'cofia', label: 'Cofia', icon: 'bi-shield-check' },
        { key: 'gafas', label: 'Gafas', icon: 'bi-glasses' },
        { key: 'guantes', label: 'Guantes', icon: 'bi-hand-index' },
        { key: 'bata', label: 'Bata', icon: 'bi-shirt' }
    ];
    
    console.log('[COMPLIANCE] Datos recibidos:', compliance);
    
    let html = '';
    items.forEach(item => {
        const pct = compliance[item.key] !== undefined ? compliance[item.key] : 0;
        const cls = pct >= 80 ? 'ok' : pct >= 60 ? 'warn' : 'danger';
        
        html += `
            <div class="compliance-bar-wrap">
                <div class="compliance-bar-header">
                    <span class="compliance-bar-label">
                        <i class="bi ${item.icon} me-2"></i>${item.label}
                    </span>
                    ${EPP.badge(`${pct}%`, cls)}
                </div>
                <div class="compliance-bar">
                    <div class="compliance-bar-fill ${cls}" style="width:${pct}%"></div>
                </div>
            </div>
        `;
    });
    
    container.innerHTML = html;
    console.log('[COMPLIANCE] Renderizado completado');
}

function renderIncidentsTable(stats, event) {
    const tbody = document.getElementById('incidentsBody');
    const pct = stats.total_detections > 0 ? Math.round((stats.correct_compliance / stats.total_detections) * 100) : 0;
    const status = pct >= 80 ? {cls:'ok',txt:'Excelente'} : pct >= 60 ? {cls:'warn',txt:'Regular'} : {cls:'danger',txt:'Crítico'};
    tbody.innerHTML = `<tr>
        <td><strong style="color:var(--text);">${event?.practice || '—'}</strong><br><small style="color:var(--text3);font-family:var(--mono);">${event?.start || '--:--'} - ${event?.end || '--:--'}</small></td>
        <td>${event?.teacher || '—'}</td>
        <td style="font-family:var(--mono);">${stats.total_detections || 0}</td>
        <td style="font-family:var(--mono);">${stats.total_alerts || 0}</td>
        <td>
            <div class="compliance-bar" style="width:100px">
                <div class="compliance-bar-fill ${status.cls}" style="width:${pct}%"></div>
            </div>
            <small style="font-family:var(--mono);font-size:10px;color:var(--text3);">${pct}%</small>
        </td>
        <td>${EPP.badge(status.txt, status.cls)}</td>
    </tr>`;
}

function renderDailyChart(hourly) {
    const ctx = document.getElementById('chartDaily')?.getContext('2d');
    if (!ctx) {
        console.error('No se encontró chartDaily');
        return;
    }
    
    if (dailyChart) {
        dailyChart.destroy();
    }
    
    console.log('[DAILY CHART] Datos horarios:', hourly);
    
    const isDark = EPP.theme.current() === 'dark';
    const textColor = isDark ? '#e8eaf0' : '#111318';
    const gridColor = isDark ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.08)';
    const blueColor = getComputedStyle(document.documentElement).getPropertyValue('--blue').trim() || '#0096ff';
    const dangerColor = getComputedStyle(document.documentElement).getPropertyValue('--danger').trim() || '#ef4444';
    
    const map = {};
    (hourly || []).forEach(h => {
        if (!map[h.hour]) {
            map[h.hour] = { d: 0, v: 0 };
        }
        map[h.hour].d += h.detections || 0;
        map[h.hour].v += h.violations || 0;
    });
    
    const labels = Object.keys(map).sort();
    const detections = labels.map(h => map[h].d);
    const violations = labels.map(h => map[h].v);
    
    console.log('[DAILY CHART] Labels:', labels);
    console.log('[DAILY CHART] Detections:', detections);
    console.log('[DAILY CHART] Violations:', violations);
    
    dailyChart = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [
                {
                    label: 'Detecciones',
                    data: detections,
                    backgroundColor: blueColor,
                    borderRadius: 4,
                    order: 2
                },
                {
                    label: 'Violaciones',
                    data: violations,
                    backgroundColor: dangerColor,
                    borderRadius: 4,
                    order: 1
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { 
                    labels: { 
                        color: textColor, 
                        font: { family: "'Space Mono', monospace", size: 10 } 
                    } 
                },
                tooltip: {
                    mode: 'index',
                    intersect: false
                }
            },
            scales: {
                x: {
                    ticks: { 
                        color: textColor, 
                        font: { family: "'Space Mono', monospace", size: 9 } 
                    },
                    grid: { color: gridColor },
                    title: {
                        display: true,
                        text: 'Hora del Día',
                        color: textColor,
                        font: { family: "'Space Mono', monospace", size: 10 }
                    }
                },
                y: {
                    beginAtZero: true,
                    ticks: { 
                        color: textColor, 
                        font: { family: "'Space Mono', monospace", size: 9 },
                        stepSize: 1
                    },
                    grid: { color: gridColor },
                    title: {
                        display: true,
                        text: 'Cantidad',
                        color: textColor,
                        font: { family: "'Space Mono', monospace", size: 10 }
                    }
                }
            }
        }
    });
    
    console.log('[DAILY CHART] Gráfica renderizada correctamente');
}

async function renderWeeklyChart() {
    const ctx = document.getElementById('chartWeekly')?.getContext('2d');
    if (!ctx) return;
    if (weeklyChart) weeklyChart.destroy();
    try {
        const res = await EPP.apiFetch(`/api/reports/weekly?year=${currentYear}&week=${currentWeek}`);
        const isDark = EPP.theme.current() === 'dark';
        const textColor = isDark ? '#e8eaf0' : '#111318';
        const gridColor = isDark ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.08)';
        const okColor = getComputedStyle(document.documentElement).getPropertyValue('--ok');
        const dangerColor = getComputedStyle(document.documentElement).getPropertyValue('--danger');
        weeklyChart = new Chart(ctx, {
            type: 'line',
            data: {
                labels: res.days || [],
                datasets: [{
                    label: 'Cumplimiento (%)',
                    data: res.compliance || [],
                    borderColor: okColor,
                    backgroundColor: okColor + '20',
                    fill: true,
                    tension: 0.4,
                    borderRadius: 4,
                    pointRadius: 5,
                    pointHoverRadius: 7
                }, {
                    label: 'No Cumplimiento (%)',
                    data: res.non_compliance || [],
                    borderColor: dangerColor,
                    backgroundColor: dangerColor + '20',
                    fill: true,
                    tension: 0.4,
                    borderRadius: 4,
                    pointRadius: 5,
                    pointHoverRadius: 7
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { labels: { color: textColor, font: { family: "'Space Mono', monospace", size: 10 } } } },
                scales: {
                    x: { ticks: { color: textColor, font: { family: "'Space Mono', monospace", size: 9 } }, grid: { color: gridColor } },
                    y: {
                        beginAtZero: true, max: 100,
                        ticks: { color: textColor, font: { family: "'Space Mono', monospace", size: 9 }, callback: function(value) { return value + '%'; } },
                        grid: { color: gridColor }
                    }
                }
            }
        });
    } catch (e) {
        console.error('Error renderWeeklyChart:', e);
    }
}

async function exportReport() {
    try {
        let payload;
        let filenameHint;

        if (selectedEvent) {
            payload = {
                type: 'event',
                date: selectedEvent.date,
                start_time: selectedEvent.start,
                end_time: selectedEvent.end,
                practice: selectedEvent.practice,
                teacher: selectedEvent.teacher,
                career: selectedEvent.career
            };
        } else {
            payload = {
                type: 'week',
                year: currentYear,
                week: currentWeek
            };
        }

        const res = await fetch('/api/reports/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        if (!res.ok) throw new Error(`Error HTTP: ${res.status}`);

        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        const disposition = res.headers.get('Content-Disposition');
        let filename = 'reporte_epp.pdf';
        if (disposition) {
            const match = disposition.match(/filename\*?=(?:UTF-8'')?([^;\n]+)/i);
            if (match) filename = match[1].replace(/"/g, '');
        } else {
            filename = selectedEvent 
                ? `reporte_${selectedEvent.practice}_${selectedEvent.date}.pdf` 
                : `reporte_semana${currentWeek}_${currentYear}.pdf`;
        }
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        EPP.toast('ok', 'Reporte exportado correctamente');
    } catch (e) {
        console.error(e);
        EPP.toast('err', 'Error al exportar el reporte');
    }
}