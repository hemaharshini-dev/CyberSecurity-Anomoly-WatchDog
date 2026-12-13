import os
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS
import json
import uuid
from pathlib import Path
from dotenv import load_dotenv
from functools import lru_cache

load_dotenv(Path(__file__).with_name('.env'))

app = Flask(__name__)
CORS(app)

RULES_FILE = 'custom_rules.json'
NOTIFICATIONS_FILE = 'notification_configs.json'

RULE_OUTPUTS = {
    'rule1': ('failed_logins.csv', 'Failed login attempts'),
    'rule2': ('failed_rule2.csv', 'Logins from blocklisted locations'),
    'rule3': ('failed_rule3.csv', 'Failed attempts for accounts with at least three failures across the stream'),
    'rule4': ('rule4_outside_hours.csv', 'Successful logins before 09:00 or from 18:00 onward'),
    'rule5': ('failed_rule5.csv', 'Starts of five-minute windows with at least three login failures'),
    'fail_success': ('rule5_failed_then_success.csv', 'Failure and subsequent success pairs within five minutes'),
    'rule6': ('failed_rule6.csv', 'Login pairs flagged for potentially impossible travel'),
}


@lru_cache(maxsize=128)
def explain_count(description, count, model):
    from groq import Groq
    with Groq(timeout=12, max_retries=0) as client:
        result = client.chat.completions.create(
            model=model, max_completion_tokens=180,
            messages=[
                {'role': 'system', 'content': (
                    'Explain a login detection in three short sentences. Give one possible benign '
                    'cause and one concrete analyst check. Only the rule and matching row count '
                    'are known. Do not infer unique incidents, compromise, trends or severity.'
                )},
                {'role': 'user', 'content': f'{description}. Matching rows: {count}.'},
            ],
        )
    summary = (result.choices[0].message.content or '').strip()
    if not summary:
        raise ValueError('Empty summary')
    return summary


@app.post('/api/<rule>/explain')
def explain_rule(rule):
    if rule not in RULE_OUTPUTS:
        return jsonify(error='Unknown rule'), 404
    if request.origin and request.origin not in ('http://localhost:3000', 'http://127.0.0.1:3000'):
        return jsonify(error='Origin denied'), 403
    filename, description = RULE_OUTPUTS[rule]
    count = len(read_csv_safe(filename))
    if not count:
        return jsonify(count=0, source='local', summary='No matching rows to explain.')
    if os.getenv('GROQ_API_KEY'):
        try:
            summary = explain_count(description, count, os.getenv('GROQ_MODEL') or 'llama-3.3-70b-versatile')
            return jsonify(count=count, source='Groq', summary=summary)
        except Exception as exc:
            # Provider errors can include sensitive request details.
            app.logger.warning('Summary unavailable (%s)', type(exc).__name__)
    return jsonify(count=count, source='local', summary=f'{description}. AI summary unavailable.')

def read_csv_safe(file_path):
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        try:
            df = pd.read_csv(file_path, keep_default_na=False)
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
        if 'diff' not in df or df.empty:
            return df

        # Pathway emits a signed change per payload. Processing time can
        # differ between an insertion and its eventual withdrawal.
        payload = [name for name in df if name not in ('time', 'diff')]
        df['diff'] = pd.to_numeric(df['diff'], errors='coerce')
        df = df.loc[df['diff'].isin([-1, 1])]
        balance = df.groupby(payload, sort=False, dropna=False, as_index=False)['diff'].sum()
        copies = balance.pop('diff').clip(lower=0).astype(int)
        return balance.loc[balance.index.repeat(copies)]
    return pd.DataFrame()

def read_rules():
    if os.path.exists(RULES_FILE):
        with open(RULES_FILE, 'r') as f:
            return json.load(f)
    return []

def write_rules(rules):
    with open(RULES_FILE, 'w') as f:
        json.dump(rules, f, indent=4)

def read_notifications():
    if os.path.exists(NOTIFICATIONS_FILE):
        with open(NOTIFICATIONS_FILE, 'r') as f:
            return json.load(f)
    return []

def write_notifications(notifications):
    with open(NOTIFICATIONS_FILE, 'w') as f:
        json.dump(notifications, f, indent=4)

@app.route('/api/rule1')
def get_rule1_data():
    df = read_csv_safe(RULE_OUTPUTS['rule1'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule1_with_llm')
def get_rule1_with_llm_data():
    df = read_csv_safe('failed_logins_with_explanations.csv')
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule2')
def get_rule2_data():
    df = read_csv_safe(RULE_OUTPUTS['rule2'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule3')
def get_rule3_data():
    df = read_csv_safe(RULE_OUTPUTS['rule3'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule4')
def get_rule4_data():
    df = read_csv_safe(RULE_OUTPUTS['rule4'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule5')
def get_rule5_data():
    df = read_csv_safe(RULE_OUTPUTS['rule5'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/fail_success')
def get_fail_success_data():
    df = read_csv_safe(RULE_OUTPUTS['fail_success'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/rule6')
def get_rule6_data():
    df = read_csv_safe(RULE_OUTPUTS['rule6'][0])
    return jsonify(df.to_dict(orient='records'))

@app.route('/api/logs')
def get_logs():
    try:
        with open('logs.csv', 'r') as f:
            logs = f.readlines()
        return jsonify(logs)
    except FileNotFoundError:
        return jsonify([])

@app.route('/api/rules', methods=['GET', 'POST'])
def handle_rules():
    if request.method == 'GET':
        rules = read_rules()
        return jsonify(rules)
    elif request.method == 'POST':
        new_rule = request.json
        new_rule['id'] = str(uuid.uuid4())
        rules = read_rules()
        rules.append(new_rule)
        write_rules(rules)
        return jsonify(new_rule), 201

@app.route('/api/rules/<rule_id>', methods=['PUT', 'DELETE'])
def handle_single_rule(rule_id):
    rules = read_rules()
    rule_index = next((i for i, rule in enumerate(rules) if rule['id'] == rule_id), None)

    if rule_index is None:
        return jsonify({'message': 'Rule not found'}), 404

    if request.method == 'PUT':
        updated_rule = request.json
        rules[rule_index] = {**rules[rule_index], **updated_rule}
        write_rules(rules)
        return jsonify(rules[rule_index])
    elif request.method == 'DELETE':
        del rules[rule_index]
        write_rules(rules)
        return jsonify({'message': 'Rule deleted'}), 204

@app.route('/api/notifications', methods=['GET', 'POST'])
def handle_notifications():
    if request.method == 'GET':
        notifications = read_notifications()
        return jsonify(notifications)
    elif request.method == 'POST':
        new_notification = request.json
        new_notification['id'] = str(uuid.uuid4())
        notifications = read_notifications()
        notifications.append(new_notification)
        write_notifications(notifications)
        return jsonify(new_notification), 201

@app.route('/api/notifications/<notification_id>', methods=['PUT', 'DELETE'])
def handle_single_notification(notification_id):
    notifications = read_notifications()
    notification_index = next((i for i, notification in enumerate(notifications) if notification['id'] == notification_id), None)

    if notification_index is None:
        return jsonify({'message': 'Notification not found'}), 404

    if request.method == 'PUT':
        updated_notification = request.json
        notifications[notification_index] = {**notifications[notification_index], **updated_notification}
        write_notifications(notifications)
        return jsonify(notifications[notification_index])
    elif request.method == 'DELETE':
        del notifications[notification_index]
        write_notifications(notifications)
        return jsonify({'message': 'Notification deleted'}), 204

if __name__ == '__main__':
    app.run()
