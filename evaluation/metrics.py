from typing import List, Dict, Any

def compute_overall_metrics(episodes: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not episodes:
        return {
            'total_episodes': 0,
            'success_rate': 0.0,
            'average_reward': 0.0,
            'average_iterations': 0.0,
            'average_churn': 0.0,
            'average_files_changed': 0.0,
            'average_lines_changed': 0.0,
            'average_duration': 0.0
        }

    n = len(episodes)
    successes = sum(1 for e in episodes if e.get('status') == 'success' or e.get('success'))
    rewards = [e.get('reward') for e in episodes if e.get('reward') is not None]
    iterations = [e.get('iterations', 1) for e in episodes]
    churns = [e.get('editing_churn', 0.0) for e in episodes]
    files = [e.get('files_changed', 0) for e in episodes]
    lines = [(e.get('lines_added', 0) + e.get('lines_removed', 0)) for e in episodes]
    durations = [e.get('duration', e.get('execution_time', 0.0)) for e in episodes]

    return {
        'total_episodes': n,
        'successful_episodes': successes,
        'success_rate': round(successes / n, 4),
        'average_reward': round(sum(rewards) / len(rewards), 3) if rewards else 0.0,
        'average_iterations': round(sum(iterations) / n, 2),
        'average_churn': round(sum(churns) / n, 3),
        'average_files_changed': round(sum(files) / n, 2),
        'average_lines_changed': round(sum(lines) / n, 2),
        'average_duration_seconds': round(sum(durations) / n, 2)
    }
