#!/usr/bin/env python3
"""
Supply Chain Delivery Failure Analysis System
Analyzes multi-domain logistics data to identify root causes of delivery failures
"""

import pandas as pd
from datetime import datetime, timedelta
from collections import Counter, defaultdict
import warnings
warnings.filterwarnings('ignore')

class SupplyChainAnalyzer:
    def __init__(self, data_path='dataset/'):
        """Load all CSV files and establish relationships"""
        print("Loading data files...")
        self.data_path = data_path
        
        # Load all data
        self.orders = pd.read_csv(f'{data_path}orders.csv')
        self.clients = pd.read_csv(f'{data_path}clients.csv')
        self.warehouses = pd.read_csv(f'{data_path}warehouses.csv')
        self.drivers = pd.read_csv(f'{data_path}drivers.csv')
        self.warehouse_logs = pd.read_csv(f'{data_path}warehouse_logs.csv')
        self.fleet_logs = pd.read_csv(f'{data_path}fleet_logs.csv')
        self.external_factors = pd.read_csv(f'{data_path}external_factors.csv')
        self.feedback = pd.read_csv(f'{data_path}feedback.csv')
        
        # Convert date columns
        date_columns = ['order_date', 'promised_delivery_date', 'actual_delivery_date']
        for col in date_columns:
            self.orders[col] = pd.to_datetime(self.orders[col], errors='coerce')
        
        self.warehouse_logs['dispatch_time'] = pd.to_datetime(self.warehouse_logs['dispatch_time'], errors='coerce')
        self.warehouse_logs['picking_start'] = pd.to_datetime(self.warehouse_logs['picking_start'], errors='coerce')
        self.warehouse_logs['picking_end'] = pd.to_datetime(self.warehouse_logs['picking_end'], errors='coerce')
        self.fleet_logs['departure_time'] = pd.to_datetime(self.fleet_logs['departure_time'], errors='coerce')
        self.fleet_logs['arrival_time'] = pd.to_datetime(self.fleet_logs['arrival_time'], errors='coerce')
        self.external_factors['recorded_at'] = pd.to_datetime(self.external_factors['recorded_at'], errors='coerce')
        
        print(f"✓ Loaded {len(self.orders)} orders from {len(self.clients)} clients")
        print(f"✓ {len(self.warehouses)} warehouses, {len(self.drivers)} drivers")
        print(f"✓ {len(self.feedback)} feedback entries\n")
    
    def get_merged_data(self, order_ids=None):
        """Create comprehensive view by joining all tables"""
        df = self.orders.copy()
        
        if order_ids is not None:
            df = df[df['order_id'].isin(order_ids)]
        
        # Merge with other tables with proper suffix handling
        df = df.merge(self.warehouse_logs, on='order_id', how='left', suffixes=('', '_wh'))
        df = df.merge(self.fleet_logs, on='order_id', how='left', suffixes=('', '_fleet'))
        df = df.merge(self.external_factors, on='order_id', how='left', suffixes=('', '_ext'))
        df = df.merge(self.feedback, on='order_id', how='left', suffixes=('', '_fb'))
        df = df.merge(self.clients, on='client_id', how='left', suffixes=('', '_client'))
        df = df.merge(self.warehouses, on='warehouse_id', how='left', suffixes=('', '_warehouse'))
        
        return df
    
    def analyze_city_delays(self, city_name, date_str=None):
        """Q1: Why were deliveries delayed in city X yesterday?"""
        print(f"\n{'='*80}")
        print(f"Q1: Analyzing delivery delays in {city_name}")
        print(f"{'='*80}\n")
        
        # Filter by city
        city_orders = self.orders[self.orders['city'] == city_name].copy()
        
        if date_str:
            target_date = pd.to_datetime(date_str)
        else:
            # Use most recent date in data as "yesterday"
            target_date = city_orders['order_date'].max() - timedelta(days=1)
        
        # Get delayed/failed orders
        delayed = city_orders[
            (city_orders['order_date'].dt.date == target_date.date()) &
            ((city_orders['status'] == 'Failed') | 
             (city_orders['status'] == 'Returned') |
             (city_orders['actual_delivery_date'] > city_orders['promised_delivery_date']))
        ]
        
        print(f"Date analyzed: {target_date.date()}")
        print(f"Total orders in {city_name}: {len(city_orders)}")
        print(f"Delayed/Failed orders: {len(delayed)}\n")
        
        if len(delayed) == 0:
            print("No significant delays found.")
            return
        
        # Get comprehensive data
        merged = self.get_merged_data(delayed['order_id'].tolist())
        
        # Analyze root causes
        print("ROOT CAUSES IDENTIFIED:\n")
        
        # 1. Failure reasons
        if 'failure_reason' in merged.columns:
            failure_counts = merged['failure_reason'].value_counts()
            print("1. Direct Failure Reasons:")
            for reason, count in failure_counts.head(5).items():
                if pd.notna(reason):
                    pct = (count / len(delayed)) * 100
                    print(f"   • {reason}: {count} orders ({pct:.1f}%)")
        
        # 2. External factors
        print("\n2. External Factors:")
        traffic_counts = merged['traffic_condition'].value_counts()
        weather_counts = merged['weather_condition'].value_counts()
        event_counts = merged['event_type'].value_counts()
        
        print(f"   • Heavy traffic: {traffic_counts.get('Heavy', 0)} orders")
        print(f"   • Adverse weather (Rain/Fog): {merged['weather_condition'].isin(['Rain', 'Fog']).sum()} orders")
        if len(event_counts) > 0:
            print(f"   • Special events: {event_counts.to_dict()}")
        
        # 3. Fleet/GPS delays
        print("\n3. Fleet & Logistics Issues:")
        gps_delays = merged['gps_delay_notes'].value_counts()
        for note, count in gps_delays.head(3).items():
            if pd.notna(note):
                print(f"   • {note}: {count} occurrences")
        
        # 4. Warehouse delays
        print("\n4. Warehouse Operations:")
        wh_notes = merged['notes'].value_counts()
        for note, count in wh_notes.head(3).items():
            if pd.notna(note):
                print(f"   • {note}: {count} occurrences")
        
        # Summary
        print("\n" + "="*80)
        print("SUMMARY:")
        top_cause = merged['failure_reason'].mode()[0] if len(merged['failure_reason'].mode()) > 0 else "Multiple factors"
        print(f"Primary cause: {top_cause}")
        print(f"Heavy traffic affected {(traffic_counts.get('Heavy', 0) / len(delayed) * 100):.1f}% of delays")
        print("="*80)
    
    def analyze_client_failures(self, client_id, days=7):
        """Q2: Why did Client X's orders fail in the past week?"""
        print(f"\n{'='*80}")
        print(f"Q2: Analyzing Client {client_id} order failures (last {days} days)")
        print(f"{'='*80}\n")
        
        # Get client info
        client = self.clients[self.clients['client_id'] == client_id].iloc[0]
        print(f"Client: {client['client_name']}")
        print(f"Location: {client['city']}, {client['state']}\n")
        
        # Filter orders
        recent_date = self.orders['order_date'].max() - timedelta(days=days)
        client_orders = self.orders[
            (self.orders['client_id'] == client_id) &
            (self.orders['order_date'] >= recent_date)
        ]
        
        failed = client_orders[client_orders['status'].isin(['Failed', 'Returned'])]
        
        print(f"Total orders: {len(client_orders)}")
        print(f"Failed orders: {len(failed)} ({len(failed)/len(client_orders)*100:.1f}%)\n")
        
        if len(failed) == 0:
            print("No failures found.")
            return
        
        # Get detailed analysis
        merged = self.get_merged_data(failed['order_id'].tolist())
        
        print("FAILURE ANALYSIS:\n")
        
        # 1. Failure reasons
        print("1. Primary Failure Reasons:")
        failure_dist = merged['failure_reason'].value_counts()
        for reason, count in failure_dist.items():
            if pd.notna(reason):
                print(f"   • {reason}: {count} orders ({count/len(failed)*100:.1f}%)")
        
        # 2. Geographic patterns
        print("\n2. Delivery Locations:")
        city_dist = failed['city'].value_counts()
        for city, count in city_dist.head(3).items():
            print(f"   • {city}: {count} failures")
        
        # 3. Customer feedback patterns
        print("\n3. Customer Complaints:")
        feedback_pattern = merged['feedback_text'].value_counts()
        for feedback, count in feedback_pattern.head(3).items():
            if pd.notna(feedback):
                print(f"   • \"{feedback}\": {count} times")
        
        # 4. Operational issues
        print("\n4. Operational Bottlenecks:")
        wh_issues = merged['notes'].value_counts()
        fleet_issues = merged['gps_delay_notes'].value_counts()
        
        if len(wh_issues) > 0:
            print("   Warehouse:")
            for issue, count in wh_issues.head(2).items():
                if pd.notna(issue):
                    print(f"     - {issue}: {count} times")
        
        if len(fleet_issues) > 0:
            print("   Delivery:")
            for issue, count in fleet_issues.head(2).items():
                if pd.notna(issue):
                    print(f"     - {issue}: {count} times")
        
        print("\n" + "="*80)
        print("RECOMMENDATIONS:")
        if 'Stockout' in failure_dist.index:
            print("• Address inventory management - stockouts are causing failures")
        if 'Address not found' in str(fleet_issues.index):
            print("• Implement address verification system before dispatch")
        if merged['traffic_condition'].value_counts().get('Heavy', 0) > len(failed) * 0.3:
            print("• Consider alternative delivery time windows to avoid traffic")
        print("="*80)
    
    def analyze_warehouse_failures(self, warehouse_id, month_str='August'):
        """Q3: Explain top reasons for delivery failures linked to Warehouse B in August"""
        print(f"\n{'='*80}")
        print(f"Q3: Analyzing Warehouse {warehouse_id} failures in {month_str}")
        print(f"{'='*80}\n")
        
        # Get warehouse info
        warehouse = self.warehouses[self.warehouses['warehouse_id'] == warehouse_id].iloc[0]
        print(f"Warehouse: {warehouse['warehouse_name']}")
        print(f"Location: {warehouse['city']}, {warehouse['state']}")
        print(f"Capacity: {warehouse['capacity']}\n")
        
        # Filter by warehouse and month
        month_map = {
            'January': 1, 'February': 2, 'March': 3, 'April': 4,
            'May': 5, 'June': 6, 'July': 7, 'August': 8,
            'September': 9, 'October': 10, 'November': 11, 'December': 12
        }
        target_month = month_map.get(month_str, 8)
        
        # Get warehouse orders
        wh_logs = self.warehouse_logs[self.warehouse_logs['warehouse_id'] == warehouse_id]
        wh_order_ids = wh_logs['order_id'].tolist()
        
        wh_orders = self.orders[
            (self.orders['order_id'].isin(wh_order_ids)) &
            (self.orders['order_date'].dt.month == target_month)
        ]
        
        failed = wh_orders[wh_orders['status'].isin(['Failed', 'Returned'])]
        
        print(f"Total orders processed: {len(wh_orders)}")
        print(f"Failed deliveries: {len(failed)} ({len(failed)/len(wh_orders)*100:.1f}% failure rate)\n")
        
        if len(failed) == 0:
            print("No failures recorded.")
            return
        
        # Detailed analysis
        merged = self.get_merged_data(failed['order_id'].tolist())
        
        print("TOP FAILURE REASONS:\n")
        
        # Categorize causes
        causes = {
            'Warehouse Operations': [],
            'Delivery & Fleet': [],
            'External Factors': [],
            'Inventory Issues': []
        }
        
        # 1. Warehouse issues
        wh_notes = merged['notes'].value_counts()
        for note, count in wh_notes.items():
            if pd.notna(note):
                causes['Warehouse Operations'].append((note, count))
        
        # 2. Delivery issues
        fleet_notes = merged['gps_delay_notes'].value_counts()
        for note, count in fleet_notes.items():
            if pd.notna(note):
                causes['Delivery & Fleet'].append((note, count))
        
        # 3. External factors
        traffic_heavy = (merged['traffic_condition'] == 'Heavy').sum()
        weather_bad = merged['weather_condition'].isin(['Rain', 'Fog']).sum()
        if traffic_heavy > 0:
            causes['External Factors'].append(('Heavy traffic', traffic_heavy))
        if weather_bad > 0:
            causes['External Factors'].append(('Adverse weather', weather_bad))
        
        # 4. Inventory
        failure_reasons = merged['failure_reason'].value_counts()
        for reason, count in failure_reasons.items():
            if pd.notna(reason) and 'stock' in reason.lower():
                causes['Inventory Issues'].append((reason, count))
            elif pd.notna(reason):
                causes['Delivery & Fleet'].append((reason, count))
        
        # Print categorized causes
        for category, issues in causes.items():
            if issues:
                print(f"{category}:")
                sorted_issues = sorted(issues, key=lambda x: x[1], reverse=True)[:3]
                for issue, count in sorted_issues:
                    pct = (count / len(failed)) * 100
                    print(f"   • {issue}: {count} orders ({pct:.1f}%)")
                print()
        
        print("="*80)
        print("KEY INSIGHTS:")
        
        # Calculate dispatch delays - use warehouse_logs directly to avoid column conflicts
        wh_data_direct = self.warehouse_logs[
            self.warehouse_logs['order_id'].isin(failed['order_id'].tolist())
        ].copy()
        
        if len(wh_data_direct) > 0:
            wh_data_direct = wh_data_direct.dropna(subset=['picking_start', 'picking_end'])
            if len(wh_data_direct) > 0:
                avg_picking = (wh_data_direct['picking_end'] - wh_data_direct['picking_start']).dt.total_seconds().mean() / 60
                print(f"• Average picking time: {avg_picking:.1f} minutes")
        
        slow_packing_count = (merged['notes'] == 'Slow packing').sum()
        if slow_packing_count > 0:
            print(f"• Slow packing affected {slow_packing_count} orders - staffing issue?")
        
        stockout_count = (merged['failure_reason'] == 'Stockout').sum()
        if stockout_count > 0:
            print(f"• Stockout issues: {stockout_count} orders - inventory planning needed")
        
        print("="*80)
    
    def compare_city_failures(self, city_a, city_b, month_str='last month'):
        """Q4: Compare delivery failure causes between City A and City B"""
        print(f"\n{'='*80}")
        print(f"Q4: Comparing delivery failures: {city_a} vs {city_b}")
        print(f"{'='*80}\n")
        
        # Get last month's data
        recent_month = self.orders['order_date'].max() - timedelta(days=30)
        
        city_a_orders = self.orders[
            (self.orders['city'] == city_a) &
            (self.orders['order_date'] >= recent_month)
        ]
        
        city_b_orders = self.orders[
            (self.orders['city'] == city_b) &
            (self.orders['order_date'] >= recent_month)
        ]
        
        city_a_failed = city_a_orders[city_a_orders['status'].isin(['Failed', 'Returned'])]
        city_b_failed = city_b_orders[city_b_orders['status'].isin(['Failed', 'Returned'])]
        
        print(f"{city_a}:")
        print(f"  Total orders: {len(city_a_orders)}")
        print(f"  Failed: {len(city_a_failed)} ({len(city_a_failed)/len(city_a_orders)*100:.1f}%)\n")
        
        print(f"{city_b}:")
        print(f"  Total orders: {len(city_b_orders)}")
        print(f"  Failed: {len(city_b_failed)} ({len(city_b_failed)/len(city_b_orders)*100:.1f}%)\n")
        
        # Detailed comparison
        merged_a = self.get_merged_data(city_a_failed['order_id'].tolist())
        merged_b = self.get_merged_data(city_b_failed['order_id'].tolist())
        
        print("COMPARATIVE ANALYSIS:\n")
        
        # Failure reasons
        print("1. Failure Reasons Comparison:")
        print(f"\n   {city_a}:")
        for reason, count in merged_a['failure_reason'].value_counts().head(3).items():
            if pd.notna(reason):
                print(f"     • {reason}: {count} ({count/len(city_a_failed)*100:.1f}%)")
        
        print(f"\n   {city_b}:")
        for reason, count in merged_b['failure_reason'].value_counts().head(3).items():
            if pd.notna(reason):
                print(f"     • {reason}: {count} ({count/len(city_b_failed)*100:.1f}%)")
        
        # External factors
        print("\n2. External Factor Impact:")
        
        traffic_a = (merged_a['traffic_condition'] == 'Heavy').sum()
        traffic_b = (merged_b['traffic_condition'] == 'Heavy').sum()
        
        weather_a = merged_a['weather_condition'].isin(['Rain', 'Fog']).sum()
        weather_b = merged_b['weather_condition'].isin(['Rain', 'Fog']).sum()
        
        print(f"\n   {city_a}:")
        print(f"     • Heavy traffic: {traffic_a} orders ({traffic_a/len(city_a_failed)*100:.1f}%)")
        print(f"     • Bad weather: {weather_a} orders ({weather_a/len(city_a_failed)*100:.1f}%)")
        
        print(f"\n   {city_b}:")
        print(f"     • Heavy traffic: {traffic_b} orders ({traffic_b/len(city_b_failed)*100:.1f}%)")
        print(f"     • Bad weather: {weather_b} orders ({weather_b/len(city_b_failed)*100:.1f}%)")
        
        # Delivery issues
        print("\n3. Delivery Issues:")
        
        print(f"\n   {city_a}:")
        for issue, count in merged_a['gps_delay_notes'].value_counts().head(2).items():
            if pd.notna(issue):
                print(f"     • {issue}: {count}")
        
        print(f"\n   {city_b}:")
        for issue, count in merged_b['gps_delay_notes'].value_counts().head(2).items():
            if pd.notna(issue):
                print(f"     • {issue}: {count}")
        
        print("\n" + "="*80)
        print("KEY DIFFERENCES:")
        
        if traffic_a/len(city_a_failed) > traffic_b/len(city_b_failed) * 1.5:
            print(f"• {city_a} has significantly more traffic-related delays")
        elif traffic_b/len(city_b_failed) > traffic_a/len(city_a_failed) * 1.5:
            print(f"• {city_b} has significantly more traffic-related delays")
        
        if len(city_a_failed)/len(city_a_orders) > len(city_b_failed)/len(city_b_orders) * 1.2:
            print(f"• {city_a} has higher overall failure rate - needs operational focus")
        elif len(city_b_failed)/len(city_b_orders) > len(city_a_failed)/len(city_a_orders) * 1.2:
            print(f"• {city_b} has higher overall failure rate - needs operational focus")
        
        print("="*80)
    
    def predict_festival_failures(self, festival_period='Diwali'):
        """Q5: What are likely causes of delivery failures during festival period?"""
        print(f"\n{'='*80}")
        print(f"Q5: Predicting failure causes during {festival_period} festival period")
        print(f"{'='*80}\n")
        
        # Analyze historical holiday/event data
        holiday_orders = self.orders.merge(
            self.external_factors[self.external_factors['event_type'] == 'Holiday'],
            on='order_id',
            how='inner'
        )
        
        holiday_failed = holiday_orders[holiday_orders['status'].isin(['Failed', 'Returned'])]
        
        print(f"Historical festival/holiday data:")
        print(f"  Total orders during holidays: {len(holiday_orders)}")
        print(f"  Failed orders: {len(holiday_failed)} ({len(holiday_failed)/len(holiday_orders)*100:.1f}%)\n")
        
        if len(holiday_failed) == 0:
            print("Insufficient historical data.")
            return
        
        # Analyze patterns
        merged = self.get_merged_data(holiday_failed['order_id'].tolist())
        
        print("PREDICTED FAILURE CAUSES:\n")
        
        # Volume surge impact
        daily_orders = holiday_orders.groupby(holiday_orders['order_date'].dt.date).size()
        avg_daily = daily_orders.mean()
        peak_daily = daily_orders.max()
        
        print(f"1. Volume Surge Impact:")
        print(f"   • Average daily orders: {avg_daily:.0f}")
        print(f"   • Peak daily orders: {peak_daily:.0f} ({peak_daily/avg_daily:.1f}x normal)")
        print(f"   • Expected capacity strain: High\n")
        
        # Failure patterns
        print("2. Historical Failure Patterns:")
        failure_dist = merged['failure_reason'].value_counts()
        for reason, count in failure_dist.head(4).items():
            if pd.notna(reason):
                pct = (count / len(holiday_failed)) * 100
                print(f"   • {reason}: {pct:.1f}% of failures")
        
        # Operational bottlenecks
        print("\n3. Operational Bottlenecks:")
        
        wh_issues = merged['notes'].value_counts()
        if len(wh_issues) > 0:
            print("   Warehouse:")
            for issue, count in wh_issues.head(2).items():
                if pd.notna(issue):
                    print(f"     - {issue}: {count} occurrences")
        
        fleet_issues = merged['gps_delay_notes'].value_counts()
        if len(fleet_issues) > 0:
            print("   Delivery:")
            for issue, count in fleet_issues.head(2).items():
                if pd.notna(issue):
                    print(f"     - {issue}: {count} occurrences")
        
        # External factors
        traffic_impact = (merged['traffic_condition'] == 'Heavy').sum() / len(merged) * 100
        print(f"\n4. External Conditions:")
        print(f"   • Heavy traffic: {traffic_impact:.1f}% of failures")
        
        print("\n" + "="*80)
        print("PREPARATION RECOMMENDATIONS:\n")
        
        print("1. Capacity Planning:")
        print(f"   • Increase warehouse staff by {int((peak_daily/avg_daily - 1) * 100)}%")
        print(f"   • Onboard {int((peak_daily/avg_daily - 1) * 20)} additional drivers")
        
        print("\n2. Inventory Management:")
        stockout_rate = (merged['failure_reason'] == 'Stockout').sum() / len(merged) * 100
        if stockout_rate > 10:
            print(f"   • Stockouts caused {stockout_rate:.1f}% of failures")
            print("   • Increase safety stock by 50% for high-demand items")
            print("   • Implement real-time inventory tracking")
        
        print("\n3. Delivery Optimization:")
        if traffic_impact > 30:
            print("   • Heavy traffic is major factor")
            print("   • Schedule deliveries during off-peak hours (6-9 AM, 8-11 PM)")
            print("   • Use route optimization software")
        
        address_issues = (merged['gps_delay_notes'] == 'Address not found').sum()
        if address_issues > len(merged) * 0.15:
            print("   • Address verification caused issues")
            print("   • Implement customer address confirmation system")
            print("   • Pre-verify addresses for festival orders")
        
        print("\n4. Customer Communication:")
        print("   • Set realistic delivery expectations (add 1-2 day buffer)")
        print("   • Send proactive updates on order status")
        print("   • Provide live tracking")
        
        print("="*80)
    
    def simulate_volume_increase(self, new_client_id, monthly_orders=20000):
        """Q6: Impact analysis of onboarding new high-volume client"""
        print(f"\n{'='*80}")
        print(f"Q6: Impact Analysis - Onboarding Client with {monthly_orders:,} monthly orders")
        print(f"{'='*80}\n")
        
        # Current baseline metrics
        monthly_baseline = self.orders[
            self.orders['order_date'] >= (self.orders['order_date'].max() - timedelta(days=30))
        ]
        
        current_volume = len(monthly_baseline)
        current_failures = len(monthly_baseline[monthly_baseline['status'].isin(['Failed', 'Returned'])])
        current_failure_rate = current_failures / current_volume * 100
        
        print("CURRENT BASELINE:")
        print(f"  Monthly order volume: {current_volume:,}")
        print(f"  Monthly failures: {current_failures:,}")
        print(f"  Failure rate: {current_failure_rate:.2f}%\n")
        
        # Projected impact
        new_volume = current_volume + monthly_orders
        volume_increase_pct = (monthly_orders / current_volume) * 100
        
        print("PROJECTED IMPACT:")
        print(f"  New monthly volume: {new_volume:,}")
        print(f"  Volume increase: +{volume_increase_pct:.1f}%\n")
        
        # Analyze failure risk factors
        merged = self.get_merged_data()
        failed = merged[merged['status'].isin(['Failed', 'Returned'])]
        
        print("NEW FAILURE RISKS:\n")
        
        # 1. Capacity constraints
        print("1. Capacity Constraints:")
        
        # Warehouse capacity
        wh_utilization = self.warehouse_logs.groupby('warehouse_id').size()
        wh_capacity = self.warehouses.set_index('warehouse_id')['capacity']
        wh_util_pct = (wh_utilization / wh_capacity * 100).mean()
        
        new_util_pct = wh_util_pct * (1 + volume_increase_pct / 100)
        
        print(f"   • Current warehouse utilization: {wh_util_pct:.1f}%")
        print(f"   • Projected utilization: {new_util_pct:.1f}%")
        
        if new_util_pct > 85:
            print(f"   ⚠️  CRITICAL: Warehouse capacity will be exceeded!")
            print(f"   • Need to expand capacity or add warehouses")
        elif new_util_pct > 70:
            print(f"   ⚠️  WARNING: Warehouse capacity approaching limits")
        
        # Driver capacity
        active_drivers = len(self.drivers[self.drivers['status'] == 'Active'])
        orders_per_driver = current_volume / active_drivers
        new_orders_per_driver = new_volume / active_drivers
        
        print(f"\n   • Current active drivers: {active_drivers}")
        print(f"   • Current orders per driver: {orders_per_driver:.1f}/month")
        print(f"   • Projected orders per driver: {new_orders_per_driver:.1f}/month")
        
        if new_orders_per_driver > orders_per_driver * 1.5:
            print(f"   ⚠️  Need to onboard ~{int(monthly_orders / orders_per_driver)} additional drivers")
        
        # 2. Failure pattern analysis
        print("\n2. Projected Failure Patterns:")
        
        # Scale up historical failure patterns
        failure_dist = failed['failure_reason'].value_counts()
        
        print(f"   Based on {current_failure_rate:.2f}% failure rate:")
        projected_failures = int(monthly_orders * current_failure_rate / 100)
        print(f"   • Expected new failures: ~{projected_failures:,}/month\n")
        
        print("   Breakdown by cause:")
        for reason, count in failure_dist.head(5).items():
            if pd.notna(reason):
                reason_rate = count / len(failed)
                projected_count = int(projected_failures * reason_rate)
                print(f"     - {reason}: ~{projected_count} orders")
        
        # 3. Operational stress points
        print("\n3. Operational Stress Points:")
        
        # Identify high-stress warehouses
        wh_failures = failed.groupby('warehouse_id').size().sort_values(ascending=False)
        high_risk_whs = wh_failures.head(3)
        
        print("   High-risk warehouses:")
        for wh_id, fail_count in high_risk_whs.items():
            if pd.notna(wh_id):
                wh_info = self.warehouses[self.warehouses['warehouse_id'] == wh_id].iloc[0]
                print(f"     - {wh_info['warehouse_name']} ({wh_info['city']}): {fail_count} historical failures")
        
        # Geographic concentration
        print("\n   Geographic risk:")
        city_failures = failed['city'].value_counts().head(3)
        for city, count in city_failures.items():
            print(f"     - {city}: {count} failures")
        
        print("\n" + "="*80)
        print("MITIGATION STRATEGIES:\n")
        
        print("1. Infrastructure Scaling:")
        if new_util_pct > 80:
            print("   • URGENT: Add warehouse capacity or open new facility")
            print(f"   • Need additional {int(monthly_orders / 1000)} units of capacity")
        print(f"   • Hire {int(monthly_orders / orders_per_driver)} new drivers")
        print("   • Upgrade IT systems for increased load")
        
        print("\n2. Process Improvements:")
        
        stockout_rate = (failed['failure_reason'] == 'Stockout').sum() / len(failed)
        if stockout_rate > 0.15:
            print("   • Implement demand forecasting system")
            print("   • Increase safety stock levels")
        
        address_rate = (failed['gps_delay_notes'] == 'Address not found').sum() / len(failed)
        if address_rate > 0.10:
            print("   • Deploy address verification before order confirmation")
            print("   • Integrate geocoding service")
        
        print("\n3. Quality Assurance:")
        print(f"   • Set SLA: maintain failure rate below {current_failure_rate + 1:.1f}%")
        print("   • Weekly performance reviews")
        print("   • Real-time monitoring dashboard")
        
        print("\n4. Risk Mitigation Timeline:")
        print("   • Month 1: Hire and train staff, upgrade infrastructure")
        print("   • Month 2: Pilot with 25% of projected volume")
        print("   • Month 3: Scale to 50% volume, monitor metrics")
        print("   • Month 4: Full onboarding if KPIs are met")
        
        print("\n5. Financial Impact:")
        avg_order_value = self.orders['amount'].mean()
        revenue_impact = monthly_orders * avg_order_value
        failure_cost = projected_failures * avg_order_value * 0.5  # Assume 50% loss per failure
        
        print(f"   • Additional monthly revenue: ₹{revenue_impact:,.0f}")
        print(f"   • Estimated failure costs: ₹{failure_cost:,.0f}")
        print(f"   • Net monthly impact: ₹{revenue_impact - failure_cost:,.0f}")
        
        print("="*80)


def main():
    """Run all analysis queries"""
    print("\n" + "="*80)
    print("SUPPLY CHAIN DELIVERY FAILURE ANALYSIS SYSTEM")
    print("="*80)
    
    # Initialize analyzer
    analyzer = SupplyChainAnalyzer()
    
    # Run all 6 analyses
    
    # Q1: City delays
    analyzer.analyze_city_delays('Mumbai')
    
    # Q2: Client failures
    analyzer.analyze_client_failures(client_id=45, days=7)
    
    # Q3: Warehouse failures
    analyzer.analyze_warehouse_failures(warehouse_id=17, month_str='August')
    
    # Q4: City comparison
    analyzer.compare_city_failures('Chennai', 'Bengaluru')
    
    # Q5: Festival preparation
    analyzer.predict_festival_failures()
    
    # Q6: Volume increase impact
    analyzer.simulate_volume_increase(new_client_id=999, monthly_orders=20000)
    
    print("\n" + "="*80)
    print("ANALYSIS COMPLETE")
    print("="*80 + "\n")


if __name__ == '__main__':
    main()

