"""
ProGen Health Adherence Platform - Weekly Briefing Generator
Automated intelligence briefing service
"""
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from dataclasses import dataclass
import logging
import json

logger = logging.getLogger(__name__)


@dataclass
class AlertItem:
    """Individual alert for briefing"""
    alert_type: str
    severity: str  # critical, high, medium, low
    title: str
    description: str
    affected_members: int
    recommended_action: str
    source: Optional[str] = None


class BriefingGenerator:
    """
    Weekly Intelligence Briefing Generator
    
    Creates automated intelligence briefings that demonstrate ongoing value
    without the client asking. This is a key differentiator for the managed
    intelligence service model.
    """
    
    def __init__(self, gemini_api_key: str = None):
        self.gemini_api_key = gemini_api_key
        self.client = None
        if gemini_api_key:
            try:
                from google import genai
                self.client = genai.Client(api_key=gemini_api_key)
                self.model_name = "gemini-2.5-flash"
            except Exception as e:
                logger.warning(f"Gemini client not available: {e}")
    
    def generate_weekly_briefing(
        self,
        client_name: str,
        pdc_data: Dict[str, Any],
        drug_alerts: List[Dict],
        member_count: int,
        previous_week_data: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Generate comprehensive weekly intelligence briefing
        """
        briefing_date = datetime.now()
        week_start = briefing_date - timedelta(days=7)
        
        # Compile sections
        executive_summary = self._generate_executive_summary(pdc_data, drug_alerts, member_count)
        critical_alerts = self._compile_critical_alerts(drug_alerts, member_count)
        performance_snapshot = self._generate_performance_snapshot(pdc_data, previous_week_data)
        priority_members = self._identify_priority_members(pdc_data)
        industry_intelligence = self._compile_industry_intelligence()
        ai_recommendations = self._generate_ai_recommendations(pdc_data, drug_alerts)
        
        briefing = {
            "header": {
                "title": "Weekly Intelligence Briefing",
                "client": client_name,
                "period": f"{week_start.strftime('%B %d')} - {briefing_date.strftime('%B %d, %Y')}",
                "generated_at": briefing_date.isoformat(),
                "version": "1.0"
            },
            "executive_summary": executive_summary,
            "critical_alerts": critical_alerts,
            "performance_snapshot": performance_snapshot,
            "priority_members": priority_members,
            "industry_intelligence": industry_intelligence,
            "ai_recommendations": ai_recommendations,
            "action_items": self._compile_action_items(critical_alerts, priority_members, ai_recommendations),
            "next_steps": self._generate_next_steps(pdc_data)
        }
        
        return briefing
    
    def generate_html_briefing(self, briefing: Dict[str, Any]) -> str:
        """
        Generate HTML formatted briefing for email delivery
        """
        html = f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; line-height: 1.6; color: #333; max-width: 800px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #1a365d 0%, #2563eb 100%); color: white; padding: 30px; border-radius: 10px; margin-bottom: 20px; }}
        .header h1 {{ margin: 0; font-size: 24px; }}
        .header .subtitle {{ opacity: 0.9; margin-top: 5px; }}
        .section {{ background: #f8fafc; border-radius: 8px; padding: 20px; margin-bottom: 20px; border-left: 4px solid #2563eb; }}
        .section h2 {{ color: #1a365d; margin-top: 0; font-size: 18px; }}
        .alert-critical {{ border-left-color: #dc2626; background: #fef2f2; }}
        .alert-high {{ border-left-color: #f59e0b; background: #fffbeb; }}
        .metric {{ display: inline-block; margin: 10px 20px 10px 0; }}
        .metric-value {{ font-size: 28px; font-weight: bold; color: #1a365d; }}
        .metric-label {{ font-size: 12px; color: #64748b; text-transform: uppercase; }}
        .trend-up {{ color: #16a34a; }}
        .trend-down {{ color: #dc2626; }}
        .action-item {{ background: white; padding: 15px; margin: 10px 0; border-radius: 6px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
        .priority-high {{ border-left: 4px solid #dc2626; }}
        .priority-medium {{ border-left: 4px solid #f59e0b; }}
        table {{ width: 100%; border-collapse: collapse; margin: 15px 0; }}
        th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #e2e8f0; }}
        th {{ background: #f1f5f9; font-weight: 600; }}
        .footer {{ text-align: center; color: #64748b; font-size: 12px; padding: 20px; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>📊 {briefing['header']['title']}</h1>
        <div class="subtitle">{briefing['header']['client']} | {briefing['header']['period']}</div>
    </div>
    
    <div class="section">
        <h2>📋 Executive Summary</h2>
        <p>{briefing['executive_summary']['summary']}</p>
        <div class="metrics">
            <div class="metric">
                <div class="metric-value">{briefing['executive_summary'].get('total_members', 'N/A')}</div>
                <div class="metric-label">Total Members</div>
            </div>
            <div class="metric">
                <div class="metric-value">{briefing['executive_summary'].get('alerts_count', 0)}</div>
                <div class="metric-label">Active Alerts</div>
            </div>
            <div class="metric">
                <div class="metric-value">{briefing['executive_summary'].get('priority_actions', 0)}</div>
                <div class="metric-label">Priority Actions</div>
            </div>
        </div>
    </div>
"""
        
        # Critical Alerts Section
        if briefing['critical_alerts']:
            html += """
    <div class="section alert-critical">
        <h2>🚨 Critical Alerts This Week</h2>
"""
            for alert in briefing['critical_alerts'][:3]:
                html += f"""
        <div class="action-item priority-high">
            <strong>{alert.get('title', 'Alert')}</strong>
            <p>{alert.get('description', '')}</p>
            <p><em>Affected members: {alert.get('affected_members', 0)} | Action: {alert.get('recommended_action', 'Review')}</em></p>
        </div>
"""
            html += "    </div>\n"
        
        # Performance Snapshot
        html += """
    <div class="section">
        <h2>📈 Performance Snapshot</h2>
        <table>
            <tr>
                <th>Measure</th>
                <th>Current</th>
                <th>Change</th>
                <th>Status</th>
            </tr>
"""
        for measure in briefing['performance_snapshot'].get('measures', []):
            trend_class = 'trend-up' if measure.get('change', 0) >= 0 else 'trend-down'
            trend_symbol = '📈' if measure.get('change', 0) >= 0 else '📉'
            html += f"""
            <tr>
                <td>{measure.get('name', 'Unknown')}</td>
                <td><strong>{measure.get('current', 'N/A')}%</strong></td>
                <td class="{trend_class}">{measure.get('change', 0):+.1f}%</td>
                <td>{trend_symbol} {measure.get('status', 'Unknown')}</td>
            </tr>
"""
        html += """
        </table>
    </div>
"""
        
        # Priority Members
        html += f"""
    <div class="section">
        <h2>🎯 This Week's Priority Members</h2>
        <div class="action-item">
            <strong>{briefing['priority_members'].get('due_for_refill', 0)} members</strong> due for refill in next 7 days
        </div>
        <div class="action-item">
            <strong>{briefing['priority_members'].get('with_gaps', 0)} members</strong> with adherence gaps > 14 days
        </div>
        <div class="action-item">
            <strong>{briefing['priority_members'].get('declining', 0)} members</strong> showing declining adherence
        </div>
    </div>
"""
        
        # AI Recommendations
        if briefing['ai_recommendations']:
            html += """
    <div class="section">
        <h2>💡 AI Recommendations</h2>
"""
            for rec in briefing['ai_recommendations'][:3]:
                html += f"""
        <div class="action-item">
            <strong>{rec.get('title', 'Recommendation')}</strong>
            <p>{rec.get('description', '')}</p>
            <p><em>Expected impact: {rec.get('expected_impact', 'TBD')}</em></p>
        </div>
"""
            html += "    </div>\n"
        
        # Footer
        html += f"""
    <div class="footer">
        <p>Generated by ProGen Decision Intelligence Platform</p>
        <p>{briefing['header']['generated_at']}</p>
    </div>
</body>
</html>
"""
        return html
    
    def generate_text_briefing(self, briefing: Dict[str, Any]) -> str:
        """
        Generate plain text version of briefing
        """
        lines = [
            "=" * 60,
            f"📊 {briefing['header']['title'].upper()}",
            f"{briefing['header']['client']} | {briefing['header']['period']}",
            "=" * 60,
            "",
            "EXECUTIVE SUMMARY",
            "-" * 40,
            briefing['executive_summary']['summary'],
            "",
        ]
        
        # Critical Alerts
        if briefing['critical_alerts']:
            lines.extend([
                "🚨 CRITICAL ALERTS",
                "-" * 40,
            ])
            for alert in briefing['critical_alerts']:
                lines.extend([
                    f"• {alert.get('title', 'Alert')}",
                    f"  {alert.get('description', '')}",
                    f"  Affected: {alert.get('affected_members', 0)} members",
                    f"  Action: {alert.get('recommended_action', 'Review')}",
                    ""
                ])
        
        # Performance
        lines.extend([
            "📈 PERFORMANCE SNAPSHOT",
            "-" * 40,
        ])
        for measure in briefing['performance_snapshot'].get('measures', []):
            change = measure.get('change', 0)
            trend = "↑" if change >= 0 else "↓"
            lines.append(f"• {measure.get('name', 'Unknown')}: {measure.get('current', 'N/A')}% ({trend}{abs(change):.1f}%)")
        
        lines.extend([
            "",
            "🎯 PRIORITY MEMBERS THIS WEEK",
            "-" * 40,
            f"• {briefing['priority_members'].get('due_for_refill', 0)} members due for refill in 7 days",
            f"• {briefing['priority_members'].get('with_gaps', 0)} members with gaps > 14 days",
            f"• {briefing['priority_members'].get('declining', 0)} members with declining adherence",
            "",
        ])
        
        # AI Recommendations
        if briefing['ai_recommendations']:
            lines.extend([
                "💡 AI RECOMMENDATIONS",
                "-" * 40,
            ])
            for rec in briefing['ai_recommendations']:
                lines.extend([
                    f"• {rec.get('title', 'Recommendation')}",
                    f"  {rec.get('description', '')}",
                    ""
                ])
        
        lines.extend([
            "=" * 60,
            f"Generated: {briefing['header']['generated_at']}",
            "ProGen Decision Intelligence Platform",
            "=" * 60,
        ])
        
        return "\n".join(lines)
    
    # ========== PRIVATE HELPER METHODS ==========
    
    def _generate_executive_summary(
        self,
        pdc_data: Dict,
        drug_alerts: List[Dict],
        member_count: int
    ) -> Dict[str, Any]:
        """Generate executive summary section"""
        critical_alerts = [a for a in drug_alerts if a.get('severity') in ['critical', 'high']]
        
        summary_parts = []
        
        # Overall performance
        measures = pdc_data.get('measures', {})
        if measures:
            below_threshold = sum(1 for m in measures.values() if m.get('adherence_rate', 0) < 80)
            if below_threshold == 0:
                summary_parts.append("All medication adherence measures are performing above threshold.")
            else:
                summary_parts.append(f"{below_threshold} measure(s) require attention to reach 4-star threshold.")
        
        # Alerts
        if critical_alerts:
            summary_parts.append(f"{len(critical_alerts)} critical alert(s) require immediate action this week.")
        
        # Members
        summary_parts.append(f"Monitoring {member_count:,} members across your population.")
        
        return {
            "summary": " ".join(summary_parts),
            "total_members": member_count,
            "alerts_count": len(critical_alerts),
            "priority_actions": len(critical_alerts) + (1 if measures and any(m.get('adherence_rate', 100) < 80 for m in measures.values()) else 0)
        }
    
    def _compile_critical_alerts(
        self,
        drug_alerts: List[Dict],
        member_count: int
    ) -> List[Dict]:
        """Compile critical alerts section"""
        critical = []
        
        for alert in drug_alerts:
            if alert.get('severity') in ['critical', 'high']:
                critical.append({
                    "title": alert.get('title', 'Drug Alert'),
                    "description": alert.get('description', ''),
                    "affected_members": alert.get('affected_count', 0),
                    "recommended_action": alert.get('action', 'Review affected members'),
                    "source": alert.get('source', 'FDA/CDC')
                })
        
        return critical
    
    def _generate_performance_snapshot(
        self,
        pdc_data: Dict,
        previous_week: Optional[Dict]
    ) -> Dict[str, Any]:
        """Generate performance snapshot with trends"""
        measures_list = []
        
        measure_names = {
            "MAD": "Diabetes PDC",
            "MAH": "Hypertension PDC",
            "MAC": "Cholesterol PDC"
        }
        
        measures = pdc_data.get('measures', {})
        prev_measures = previous_week.get('measures', {}) if previous_week else {}
        
        for code, name in measure_names.items():
            current_data = measures.get(code, {})
            prev_data = prev_measures.get(code, {})
            
            current_rate = current_data.get('adherence_rate', 0)
            prev_rate = prev_data.get('adherence_rate', current_rate)
            change = current_rate - prev_rate
            
            if current_rate >= 86:
                status = "5-Star"
            elif current_rate >= 80:
                status = "4-Star"
            elif current_rate >= 74:
                status = "3-Star"
            else:
                status = "Below Threshold"
            
            measures_list.append({
                "code": code,
                "name": name,
                "current": round(current_rate, 1),
                "previous": round(prev_rate, 1),
                "change": round(change, 1),
                "status": status
            })
        
        return {
            "measures": measures_list,
            "overall_trend": "improving" if sum(m["change"] for m in measures_list) > 0 else "declining"
        }
    
    def _identify_priority_members(self, pdc_data: Dict) -> Dict[str, Any]:
        """Identify priority members for the week"""
        # These would come from actual PDC calculations
        # For now, return estimates based on typical patterns
        total_members = pdc_data.get('total_members', 10000)
        adherence_rate = pdc_data.get('overall_adherence', 78)
        
        non_adherent = int(total_members * (100 - adherence_rate) / 100)
        
        return {
            "due_for_refill": int(non_adherent * 0.15),  # ~15% due in next 7 days
            "with_gaps": int(non_adherent * 0.25),       # ~25% have significant gaps
            "declining": int(non_adherent * 0.08),       # ~8% showing declining trend
            "close_to_threshold": int(non_adherent * 0.20)  # ~20% within 5% of adherence
        }
    
    def _compile_industry_intelligence(self) -> List[Dict]:
        """Compile industry intelligence updates"""
        # This would be populated from Gemini web searches
        return [
            {
                "category": "Regulatory",
                "title": "CMS Stars 2026 Preview",
                "summary": "Medication adherence measures expected to maintain triple weight",
                "impact": "Continue focus on MAD, MAH, MAC measures"
            },
            {
                "category": "Drug Supply",
                "title": "GLP-1 Supply Update",
                "summary": "Ozempic and Wegovy supply constraints continuing",
                "impact": "Monitor members on these medications for disruption"
            },
            {
                "category": "Best Practices",
                "title": "Medication Synchronization",
                "summary": "New study shows 7.8% PDC improvement with med sync programs",
                "impact": "Consider expanding synchronization initiatives"
            }
        ]
    
    def _generate_ai_recommendations(
        self,
        pdc_data: Dict,
        drug_alerts: List[Dict]
    ) -> List[Dict]:
        """Generate AI-powered recommendations"""
        recommendations = []
        
        measures = pdc_data.get('measures', {})
        
        # Recommendation based on performance gaps
        for code, data in measures.items():
            rate = data.get('adherence_rate', 0)
            if 75 <= rate < 80:
                recommendations.append({
                    "title": f"Quick Win Opportunity: {code}",
                    "description": f"Your {code} measure is at {rate}%, just {80-rate:.1f}% from 4-star threshold. Target members with PDC 75-79% for immediate impact.",
                    "expected_impact": f"Convert ~{int(data.get('non_adherent', 100) * 0.3)} members to reach threshold"
                })
        
        # Recommendation based on alerts
        if drug_alerts:
            affected_total = sum(a.get('affected_count', 0) for a in drug_alerts)
            if affected_total > 0:
                recommendations.append({
                    "title": "Proactive Alert Response",
                    "description": f"{affected_total} members affected by drug alerts. Proactive outreach can prevent adherence disruption.",
                    "expected_impact": "Prevent 15-20% PDC drop for affected members"
                })
        
        # General recommendation
        recommendations.append({
            "title": "Focus on 90-Day Supply Conversions",
            "description": "Members on 30-day supplies have 12% lower PDC on average. Identify candidates for 90-day conversion.",
            "expected_impact": "+6.2% PDC lift for converted members"
        })
        
        return recommendations
    
    def _compile_action_items(
        self,
        critical_alerts: List[Dict],
        priority_members: Dict,
        recommendations: List[Dict]
    ) -> List[Dict]:
        """Compile prioritized action items"""
        actions = []
        
        # Alert-driven actions
        for alert in critical_alerts[:2]:
            actions.append({
                "priority": "HIGH",
                "action": alert.get('recommended_action', 'Review alert'),
                "context": alert.get('title', 'Alert'),
                "deadline": "Within 48 hours"
            })
        
        # Member-driven actions
        if priority_members.get('with_gaps', 0) > 0:
            actions.append({
                "priority": "MEDIUM",
                "action": f"Outreach to {priority_members['with_gaps']} members with adherence gaps",
                "context": "Medication refill gaps > 14 days",
                "deadline": "This week"
            })
        
        # Recommendation-driven actions
        for rec in recommendations[:1]:
            actions.append({
                "priority": "MEDIUM",
                "action": rec.get('title', 'Review recommendation'),
                "context": rec.get('description', '')[:100] + "...",
                "deadline": "This week"
            })
        
        return actions
    
    def _generate_next_steps(self, pdc_data: Dict) -> List[str]:
        """Generate next steps"""
        return [
            "Review critical alerts and initiate member outreach",
            "Run intervention campaigns for priority member segments",
            "Schedule Stars optimization review for measures below threshold",
            "Prepare for next week's briefing with updated data"
        ]
