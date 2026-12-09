'use strict';

let currentYear, currentWeek;
let weekStart = null;
let selectedEvent = null;
let dailyChart, weeklyChart;
let calendarEvents = {};

document.addEventListener('DOMContentLoaded', () => {
    document.querySelector('[data-theme-icon]')?.addEventListener('click', toggleTheme);
    document.getElementById('btnExport')?.addEventListener('click', exportReport);
    document.getElementById('btnWeekPrev')?.addEventListener('click', () => changeWeek(-1));
    document.getElementById('btnWeekNext')?.addEventListener('click', () => changeWeek(1));
    document.getElementById('btnWeekToday')?.addEventListener('click', loadCurrentWeek);
    loadCurrentWeek();
});

function toggleTheme() {
    const html = document.documentElement;
    const currentTheme = html.getAttribute('data-theme');
    const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';
    html.setAttribute('data-theme', nextTheme);
    localStorage.setItem('theme', nextTheme);
    
    const themeBtn = document.querySelector('[data-theme-icon]');
    if (themeBtn) themeBtn.textContent = nextTheme === 'dark' ? '☀' : '☾';
    
    updateChartColorsTheme(dailyChart);
    updateChartColorsTheme(weeklyChart);
}

function updateChartColorsTheme(chart) {
    if (!chart) return;
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
    const textColor = isDark ? '#e8eaf0' : '#111318';
    const gridColor = isDark ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.08)';
    
    if (chart.options.scales?.x) {
        chart.options.scales.x.ticks.color = textColor;
        chart.options.scales.x.grid.color = gridColor;
        if (chart.options.scales.x.title) chart.options.scales.x.title.color = textColor;
    }
    if (chart.options.scales?.y) {
        chart.options.scales.y.ticks.color = textColor;
        chart.options.scales.y.grid.color = gridColor;
        if (chart.options.scales.y.title) chart.options.scales.y.title.color = textColor;
    }
    if (chart.options.plugins?.legend?.labels) {
        chart.options.plugins.legend.labels.color = textColor;
    }
    chart.update('none');
}

function mondayOf(date) {
    const d = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
    d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
    return d;
}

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
        weekStart = mondayOf(today);
        const iso = getISOWeek(weekStart);
        currentYear = iso.year;
        currentWeek = iso.week;
        await loadWeekData(currentYear, currentWeek);
    } catch (e) {
        console.error('Error loading week:', e);
        EPP.toast('err', 'Error al cargar calendario');
    }
}

async function changeWeek(dir) {
    if (!weekStart) return loadCurrentWeek();
    weekStart.setUTCDate(weekStart.getUTCDate() + dir * 7);
    const iso = getISOWeek(weekStart);
    deselectClass(true);
    await loadWeekData(iso.year, iso.week);
}

async function loadWeekData(year, week) {
    currentYear = year;
    currentWeek = week;
    EPP.setText('weekLabel', `Semana ${week} • ${year}`);
    EPP.setHTML('classesList', '<div class="text-center" style="color:var(--text3);padding:20px;"><span class="loading"></span> Cargando...</div>');
    EPP.setText('syncBadge', 'Sincronizando');

    try {
        const [calRes, summaryRes] = await Promise.allSettled([
            EPP.apiFetch(`/api/calendar/week-data?year=${year}&week=${week}`),
            EPP.apiFetch(`/api/reports/week-summary?year=${year}&week=${week}`)
        ]);

        if (calRes.status === 'fulfilled' && calRes.value.success) {
            calendarEvents = calRes.value.days || {};
            renderClassesList(calendarEvents);
        } else {
            const msg = calRes.status === 'rejected' && calRes.reason?.message === 'Calendario no configurado'
                ? 'Sin calendario configurado — agrégalo en Configuración'
                : 'Error al cargar el calendario';
            EPP.setHTML('classesList', `<div class="text-center" style="color:var(--text3);padding:20px;">${msg}</div>`);
        }

        if (summaryRes.status === 'fulfilled' && summaryRes.value.success) {
            updateWeekSummary(summaryRes.value);
        }

        EPP.setText('syncBadge', calRes.status === 'fulfilled' ? 'Sincronizado' : 'Sin calendario');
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

            const safeTitle = jsEsc(title);
            const safeTeacher = jsEsc(teacher);
            const safeCareer = jsEsc(career);
            const safeCalName = jsEsc(calName);

            const eventId = esc(`${dateStr}|${startTime}|${endTime}|${safeTitle}`);
            const activeClass = selectedEvent && selectedEvent._id === eventId ? ' active' : '';

            html += `
                <div class="class-card${activeClass}" data-event-id="${eventId}" onclick="selectEvent('${dateStr}','${startTime}','${endTime}','${safeTitle}','${safeTeacher}','${safeCareer}','${safeCalName}', this)">
                    <div class="class-title">
                        <i class="bi bi-book me-2" style="color:var(--blue);"></i>${esc(title)}
                    </div>
                    <div class="class-meta">
                        <i class="bi bi-person me-1"></i>${esc(teacher)} ·
                        <i class="bi bi-clock me-1"></i>${esc(startTime)} - ${esc(endTime)}
                    </div>
                    <div class="class-meta" style="margin-top:4px; opacity:0.8;">
                        <i class="bi bi-mortarboard me-1"></i>${esc(career)}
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
    renderWeeklyChart();
}

function renderComplianceBars(compliance) {
    const container = document.getElementById('complianceList');
    if (!container) return;
    
    const items = [
        { key: 'cofia', label: 'Cofia', icon: 'bi-shield-check' },
        { key: 'gafas', label: 'Gafas', icon: 'bi-glasses' },
        { key: 'guantes', label: 'Guantes', icon: 'bi-hand-index' },
        { key: 'bata', label: 'Bata', icon: 'bi-shirt' }
    ];
    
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
}

function renderIncidentsTable(stats, event) {
    const tbody = document.getElementById('incidentsBody');
    const pct = stats.total_detections > 0 ? Math.round((stats.correct_compliance / stats.total_detections) * 100) : 0;
    const status = pct >= 80 ? {cls:'ok',txt:'Excelente'} : pct >= 60 ? {cls:'warn',txt:'Regular'} : {cls:'danger',txt:'Crítico'};
    tbody.innerHTML = `<tr>
        <td><strong style="color:var(--text);">${esc(event?.practice || '—')}</strong><br><small style="color:var(--text3);font-family:var(--mono);">${esc(event?.start || '--:--')} - ${esc(event?.end || '--:--')}</small></td>
        <td>${esc(event?.teacher || '—')}</td>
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
    if (!ctx) return;
    
    if (dailyChart) {
        dailyChart.destroy();
    }
    
    const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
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
                    display: true,
                    position: 'top',
                    labels: {
                        color: textColor,
                        font: {
                            family: "'Space Mono', monospace",
                            size: 10
                        },
                        padding: 10,
                        usePointStyle: true
                    }
                }
            },
            scales: {
                x: {
                    ticks: {
                        color: textColor,
                        font: {
                            family: "'Space Mono', monospace",
                            size: 9
                        }
                    },
                    grid: {
                        color: gridColor,
                        drawBorder: false
                    },
                    title: {
                        display: true,
                        text: 'Hora del Día',
                        color: textColor,
                        font: {
                            family: "'Space Mono', monospace",
                            size: 10
                        }
                    }
                },
                y: {
                    beginAtZero: true,
                    ticks: {
                        color: textColor,
                        font: {
                            family: "'Space Mono', monospace",
                            size: 9
                        },
                        stepSize: 1
                    },
                    grid: {
                        color: gridColor,
                        drawBorder: false
                    },
                    title: {
                        display: true,
                        text: 'Cantidad',
                        color: textColor,
                        font: {
                            family: "'Space Mono', monospace",
                            size: 10
                        }
                    }
                }
            }
        }
    });
}

async function renderWeeklyChart() {
    const ctx = document.getElementById('chartWeekly')?.getContext('2d');
    if (!ctx) return;
    if (weeklyChart) weeklyChart.destroy();

    try {
        const res = await EPP.apiFetch(`/api/reports/weekly?year=${currentYear}&week=${currentWeek}`);

        const isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        const textColor = isDark ? '#e8eaf0' : '#111318';
        const gridColor = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.08)';
        const tooltipBg = isDark ? '#1a1e2a' : '#ffffff';
        const tooltipBorder = isDark ? '#334155' : '#e2e8f0';

        const okColor = (getComputedStyle(document.documentElement).getPropertyValue('--ok') || '#00e5a0').trim();
        const dangerColor = (getComputedStyle(document.documentElement).getPropertyValue('--danger') || '#ff4d6d').trim();

        weeklyChart = new Chart(ctx, {
            type: 'line',
            data: {
                labels: res.days || [],
                datasets: [
                    {
                        label: 'Cumplimiento (%)',
                        data: res.compliance || [],
                        borderColor: okColor,
                        backgroundColor: okColor + '30',
                        fill: true,
                        tension: 0.4,
                        borderWidth: 2,
                        pointRadius: 5,
                        pointHoverRadius: 7,
                        pointBackgroundColor: okColor,
                        pointBorderColor: isDark ? '#13161e' : '#ffffff',
                        pointBorderWidth: 2
                    },
                    {
                        label: 'No Cumplimiento (%)',
                        data: res.non_compliance || [],
                        borderColor: dangerColor,
                        backgroundColor: dangerColor + '30',
                        fill: true,
                        tension: 0.4,
                        borderWidth: 2,
                        pointRadius: 5,
                        pointHoverRadius: 7,
                        pointBackgroundColor: dangerColor,
                        pointBorderColor: isDark ? '#13161e' : '#ffffff',
                        pointBorderWidth: 2
                    }
                ]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        display: true,
                        position: 'top',
                        labels: {
                            color: textColor,
                            font: {
                                family: "'Space Mono', monospace",
                                size: 11,
                                weight: '500'
                            },
                            padding: 15,
                            usePointStyle: true,
                            pointStyle: 'circle'
                        }
                    },
                    tooltip: {
                        enabled: true,
                        backgroundColor: tooltipBg,
                        titleColor: textColor,
                        bodyColor: textColor,
                        borderColor: tooltipBorder,
                        borderWidth: 1,
                        padding: 12,
                        titleFont: { family: "'Space Mono', monospace", size: 12, weight: '600' },
                        bodyFont: { family: "'Space Mono', monospace", size: 11 },
                        displayColors: true,
                        callbacks: {
                            label: function(ctx) {
                                return ctx.dataset.label + ': ' + ctx.parsed.y.toFixed(1) + '%';
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        ticks: {
                            color: textColor,
                            font: {
                                family: "'Space Mono', monospace",
                                size: 10
                            },
                            maxRotation: 45,
                            minRotation: 45
                        },
                        grid: {
                            color: gridColor,
                            drawBorder: false
                        },
                        title: {
                            display: true,
                            text: 'Día de la Semana',
                            color: textColor,
                            font: {
                                family: "'Space Mono', monospace",
                                size: 11,
                                weight: '600'
                            },
                            padding: { top: 10 }
                        }
                    },
                    y: {
                        beginAtZero: true,
                        max: 100,
                        ticks: {
                            color: textColor,
                            font: {
                                family: "'Space Mono', monospace",
                                size: 10
                            },
                            callback: function(value) {
                                return value + '%';
                            },
                            stepSize: 20
                        },
                        grid: {
                            color: gridColor,
                            drawBorder: false
                        },
                        title: {
                            display: true,
                            text: 'Porcentaje de Cumplimiento',
                            color: textColor,
                            font: {
                                family: "'Space Mono', monospace",
                                size: 11,
                                weight: '600'
                            },
                            padding: { bottom: 10 }
                        }
                    }
                },
                interaction: {
                    mode: 'index',
                    intersect: false
                }
            }
        });
    } catch (e) {
        console.error('[WEEKLY CHART] Error:', e);
        EPP.toast('err', 'Error al cargar gráfica semanal');
    }
}

async function exportReport() {
  try {
    let payload;
    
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

    if (!res.ok) {
      const err = await res.json();
      EPP.toast('err', err.error || 'Error al generar reporte');
      return;
    }

    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    
    const disposition = res.headers.get('Content-Disposition');
    let filename = 'reporte_epp.pdf';
    
    if (disposition) {
      const match = disposition.match(/filename\*?=(?:UTF-8'')?([^;\n]+)/i);
      if (match) {
        filename = match[1].replace(/"/g, '');
      }
    }
    
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.URL.revokeObjectURL(url);
    
    EPP.toast('ok', 'Reporte exportado correctamente');
  } catch (e) {
    console.error(e);
    EPP.toast('err', 'Error al exportar el reporte');
  }
}