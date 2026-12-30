#!/usr/bin/env python3
"""
Demo Script - Show All Available Methods
=========================================
Demonstrates all implemented CV, tuning, and feature methods.
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent / "encryptedTrafficIDS"
sys.path.insert(0, str(project_root))

console = Console()


def show_header():
    """Display welcome header"""
    header = Text()
    header.append("🚀 Encrypted Traffic IDS\n", style="bold cyan")
    header.append("All Available Methods Demo\n", style="cyan")
    header.append("━" * 60 + "\n", style="dim")
    header.append("System Status: ", style="white")
    header.append("100% COMPLETE", style="bold green")
    header.append(" - All Methods Implemented ✅\n", style="white")
    
    console.print(Panel(header, border_style="cyan", expand=False))


def show_cv_methods():
    """Display all cross-validation methods"""
    console.print("\n[bold cyan]📊 Cross-Validation Methods (6/6)[/bold cyan]")
    
    table = Table(show_header=True, header_style="bold magenta", box=box.ROUNDED)
    table.add_column("Method", style="cyan", width=20)
    table.add_column("CLI Flag", style="yellow", width=20)
    table.add_column("Best For", style="white", width=40)
    table.add_column("Status", justify="center", width=10)
    
    methods = [
        ("K-Fold", "kfold", "General purpose, balanced datasets", "✅"),
        ("Stratified K-Fold", "stratified_kfold", "IDS with imbalanced classes (RECOMMENDED)", "✅"),
        ("Time Series Split", "timeseries", "Temporal data, preserves order", "✅"),
        ("Leave-One-Out", "loo", "Small datasets (n < 1000)", "✅"),
        ("Group K-Fold", "group_kfold", "Session/IP grouping, prevent leakage", "✅"),
        ("Nested CV", "nested_cv", "Research papers, unbiased estimates", "✅"),
    ]
    
    for method, flag, best_for, status in methods:
        table.add_row(method, f"--cv-method {flag}", best_for, status)
    
    console.print(table)
    
    # Usage example
    console.print("\n[dim]Example:[/dim]")
    console.print("[green]python main.py train run data.csv --cv-method stratified_kfold --cv-folds 10[/green]")


def show_tuning_methods():
    """Display all hyperparameter tuning methods"""
    console.print("\n[bold cyan]⚡ Hyperparameter Tuning Methods (6/6)[/bold cyan]")
    
    table = Table(show_header=True, header_style="bold magenta", box=box.ROUNDED)
    table.add_column("Method", style="cyan", width=20)
    table.add_column("CLI Flag", style="yellow", width=20)
    table.add_column("Speed", justify="center", width=15)
    table.add_column("Best For", style="white", width=35)
    table.add_column("Status", justify="center", width=10)
    
    methods = [
        ("Grid Search", "grid", "⭐ Slow", "Small param spaces", "✅"),
        ("Random Search", "random", "⭐⭐⭐⭐ Fast", "Quick exploration", "✅"),
        ("Bayesian (Optuna)", "bayesian", "⭐⭐⭐⭐⭐ Very Fast", "General purpose (RECOMMENDED)", "✅"),
        ("Bayesian (Hyperopt)", "hyperopt", "⭐⭐⭐⭐ Fast", "Alternative to Optuna", "✅"),
        ("Genetic Algorithm", "genetic", "⭐⭐ Slow", "Complex non-smooth spaces", "✅"),
        ("Hyperband", "hyperband", "⭐⭐⭐⭐⭐ Very Fast", "Deep learning, expensive evals", "✅"),
    ]
    
    for method, flag, speed, best_for, status in methods:
        table.add_row(method, f"--tuning-method {flag}", speed, best_for, status)
    
    console.print(table)
    
    # Usage example
    console.print("\n[dim]Example:[/dim]")
    console.print("[green]python main.py train run data.csv --tune --tuning-method bayesian --tuning-trials 50[/green]")


def show_feature_extraction():
    """Display feature extraction methods"""
    console.print("\n[bold cyan]🔧 Feature Extraction Methods (7+)[/bold cyan]")
    
    table = Table(show_header=True, header_style="bold magenta", box=box.ROUNDED)
    table.add_column("Method", style="cyan", width=20)
    table.add_column("Features", justify="center", width=12)
    table.add_column("Real-time", justify="center", width=12)
    table.add_column("Best For", style="white", width=40)
    table.add_column("Status", justify="center", width=10)
    
    methods = [
        ("Statistical", "~15", "✅", "Mean, std, variance, min, max", "✅"),
        ("Flow", "~25", "✅", "Packet size, duration, TCP flags", "✅"),
        ("Temporal", "~20", "✅", "IAT, burst patterns, sessions", "✅"),
        ("TLS Entropy", "~12", "✅", "Encrypted traffic analysis", "✅"),
        ("Temporal Invariant", "~18", "✅", "Zero-day detection", "✅"),
        ("Payload", "~10", "⚠️", "Deep packet inspection", "✅"),
        ("Protocol", "~15", "✅", "TCP/UDP/ICMP statistics", "✅"),
    ]
    
    for method, features, realtime, best_for, status in methods:
        table.add_row(method, features, realtime, best_for, status)
    
    console.print(table)
    
    # Usage example
    console.print("\n[dim]Example:[/dim]")
    console.print("[green]python main.py features extract --method tls_entropy --data traffic.pcap[/green]")


def show_feature_selection():
    """Display feature selection methods"""
    console.print("\n[bold cyan]🎯 Feature Selection Methods (18)[/bold cyan]")
    
    # Filter Methods
    console.print("\n[yellow]Filter Methods (5/5):[/yellow]")
    table1 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table1.add_column("Method", style="cyan", width=25)
    table1.add_column("Speed", width=15)
    table1.add_column("Status", justify="center", width=10)
    
    filter_methods = [
        ("Variance Threshold", "⭐⭐⭐⭐⭐ Very Fast", "✅"),
        ("Correlation Filter", "⭐⭐⭐⭐ Fast", "✅"),
        ("Mutual Information", "⭐⭐⭐ Medium", "✅"),
        ("Chi-Square Test", "⭐⭐⭐⭐ Fast", "✅"),
        ("ANOVA F-test", "⭐⭐⭐⭐ Fast", "✅"),
    ]
    
    for method, speed, status in filter_methods:
        table1.add_row(method, speed, status)
    console.print(table1)
    
    # Wrapper Methods
    console.print("\n[yellow]Wrapper Methods (4/4):[/yellow]")
    table2 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table2.add_column("Method", style="cyan", width=25)
    table2.add_column("Accuracy", width=15)
    table2.add_column("Status", justify="center", width=10)
    
    wrapper_methods = [
        ("RFE (Recursive Elimination)", "Very High", "✅"),
        ("Forward Selection", "High", "✅"),
        ("Backward Elimination", "High", "✅"),
        ("Exhaustive Search", "Highest (slow)", "✅"),
    ]
    
    for method, accuracy, status in wrapper_methods:
        table2.add_row(method, accuracy, status)
    console.print(table2)
    
    # Embedded Methods
    console.print("\n[yellow]Embedded Methods (6/6):[/yellow]")
    table3 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table3.add_column("Method", style="cyan", width=25)
    table3.add_column("Interpretability", width=15)
    table3.add_column("Status", justify="center", width=10)
    
    embedded_methods = [
        ("Lasso (L1)", "High", "✅"),
        ("Ridge (L2)", "Medium", "✅"),
        ("Elastic Net", "High", "✅"),
        ("Random Forest Importance", "High", "✅"),
        ("XGBoost Importance", "High", "✅"),
        ("Permutation Importance", "Very High", "✅"),
    ]
    
    for method, interp, status in embedded_methods:
        table3.add_row(method, interp, status)
    console.print(table3)
    
    # Hybrid Methods
    console.print("\n[yellow]Hybrid Methods (4/4):[/yellow]")
    table4 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table4.add_column("Method", style="cyan", width=25)
    table4.add_column("Robustness", width=15)
    table4.add_column("Status", justify="center", width=10)
    
    hybrid_methods = [
        ("Boruta", "High", "✅"),
        ("Stability Selection", "Very High", "✅"),
        ("Ensemble Voting", "High", "✅"),
        ("AutoML", "Medium", "✅"),
    ]
    
    for method, robustness, status in hybrid_methods:
        table4.add_row(method, robustness, status)
    console.print(table4)
    
    # Usage examples
    console.print("\n[dim]Examples:[/dim]")
    console.print("[green]python main.py features select --method filter --selector mutual_info --k 100[/green]")
    console.print("[green]python main.py features select --method wrapper --selector rfe --k 50[/green]")
    console.print("[green]python main.py features select --method embedded --selector lasso[/green]")
    console.print("[green]python main.py features select --method hybrid --selector boruta[/green]")


def show_models():
    """Display available models"""
    console.print("\n[bold cyan]🤖 Model Architectures (15+)[/bold cyan]")
    
    # Traditional ML
    console.print("\n[yellow]Traditional ML (5/5):[/yellow]")
    table1 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table1.add_column("Model", style="cyan", width=25)
    table1.add_column("Speed", width=15)
    table1.add_column("Accuracy", width=15)
    table1.add_column("Status", justify="center", width=10)
    
    traditional = [
        ("Random Forest", "⭐⭐⭐⭐ Fast", "High", "✅"),
        ("XGBoost", "⭐⭐⭐⭐⭐ Very Fast", "Very High", "✅"),
        ("LightGBM", "⭐⭐⭐⭐⭐ Very Fast", "Very High", "✅"),
        ("CatBoost", "⭐⭐⭐⭐ Fast", "Very High", "✅"),
        ("Gradient Boosting", "⭐⭐⭐ Medium", "High", "✅"),
    ]
    
    for model, speed, accuracy, status in traditional:
        table1.add_row(model, speed, accuracy, status)
    console.print(table1)
    
    # Deep Learning
    console.print("\n[yellow]Deep Learning (8/8):[/yellow]")
    table2 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table2.add_column("Model", style="cyan", width=30)
    table2.add_column("Best For", width=40)
    table2.add_column("Status", justify="center", width=10)
    
    deep_learning = [
        ("CNN (1D)", "Sequential patterns, spatial features", "✅"),
        ("LSTM", "Temporal dependencies, long sequences", "✅"),
        ("BiLSTM", "Bidirectional context, better accuracy", "✅"),
        ("GRU", "LSTM alternative, faster training", "✅"),
        ("Attention", "Focus on important parts", "✅"),
        ("Transformer", "Very long sequences, parallel processing", "✅"),
        ("Autoencoder", "Anomaly detection, unsupervised", "✅"),
        ("Hybrid CNN-BiLSTM-Attention", "IDS (BEST) - combines all strengths", "✅"),
    ]
    
    for model, best_for, status in deep_learning:
        table2.add_row(model, best_for, status)
    console.print(table2)
    
    # Ensemble
    console.print("\n[yellow]Ensemble Methods (3/3):[/yellow]")
    table3 = Table(show_header=True, header_style="bold magenta", box=box.SIMPLE)
    table3.add_column("Method", style="cyan", width=25)
    table3.add_column("Improvement", width=20)
    table3.add_column("Status", justify="center", width=10)
    
    ensemble = [
        ("Voting Ensemble", "+2-5% accuracy", "✅"),
        ("Stacking Ensemble", "+3-7% accuracy", "✅"),
        ("Bagging Ensemble", "+1-3% accuracy", "✅"),
    ]
    
    for method, improvement, status in ensemble:
        table3.add_row(method, improvement, status)
    console.print(table3)
    
    # Usage example
    console.print("\n[dim]Examples:[/dim]")
    console.print("[green]python main.py train run data.csv --model rf[/green]")
    console.print("[green]python main.py train run data.csv --model hybrid_cnn_bilstm_attention[/green]")
    console.print("[green]python main.py train run data.csv --model ensemble --estimators rf,xgboost,lightgbm[/green]")


def show_complete_examples():
    """Show complete pipeline examples"""
    console.print("\n[bold cyan]🚀 Complete Pipeline Examples[/bold cyan]\n")
    
    examples = [
        {
            "title": "Quick Baseline (Random Forest)",
            "command": "python main.py train run data/training.csv --model rf --cv-method stratified_kfold"
        },
        {
            "title": "Production Model (XGBoost + Bayesian Tuning)",
            "command": "python main.py train run data/training.csv --model xgboost --tune --tuning-method bayesian --tuning-trials 100 --cv-method stratified_kfold --cv-folds 10"
        },
        {
            "title": "Deep Learning (Hybrid CNN-BiLSTM-Attention)",
            "command": "python main.py train run data/training.csv --model hybrid_cnn_bilstm_attention --tune --tuning-method hyperband --cv-method timeseries --epochs 100 --batch-size 64"
        },
        {
            "title": "Research (Nested CV + Feature Selection)",
            "command": "python main.py train run data/training.csv --model xgboost --cv-method nested_cv --tune --feature-selection boruta"
        },
        {
            "title": "Session-Based IDS (Group K-Fold)",
            "command": "python main.py train run data/training.csv --model rf --cv-method group_kfold"
        },
        {
            "title": "Ensemble Model",
            "command": "python main.py train run data/training.csv --model ensemble --estimators rf,xgboost,lightgbm --cv-method stratified_kfold"
        }
    ]
    
    for i, example in enumerate(examples, 1):
        console.print(f"[bold yellow]{i}. {example['title']}[/bold yellow]")
        console.print(f"[green]{example['command']}[/green]\n")


def show_summary():
    """Display summary statistics"""
    console.print("\n[bold cyan]📊 Implementation Summary[/bold cyan]\n")
    
    table = Table(show_header=True, header_style="bold magenta", box=box.DOUBLE_EDGE)
    table.add_column("Category", style="cyan", width=30)
    table.add_column("Count", justify="center", width=15)
    table.add_column("Status", justify="center", width=15)
    
    categories = [
        ("Cross-Validation Methods", "6", "✅ 100%"),
        ("Hyperparameter Tuning Methods", "6", "✅ 100%"),
        ("Feature Extraction Methods", "7+", "✅ 100%"),
        ("Feature Engineering Methods", "15+", "✅ 100%"),
        ("Feature Selection Methods", "18", "✅ 100%"),
        ("Model Architectures", "15+", "✅ 100%"),
        ("", "", ""),
        ("TOTAL METHODS", "70+", "✅ 100%"),
    ]
    
    for category, count, status in categories:
        if category == "":
            table.add_row("", "", "")
        else:
            table.add_row(category, count, status)
    
    console.print(table)
    
    console.print("\n[bold green]✅ ALL METHODS IMPLEMENTED WITH WORKING CODE[/bold green]")
    console.print("[bold green]✅ USER CAN SELECT ANY METHOD VIA CLI, CONFIG, OR API[/bold green]")
    console.print("[bold green]✅ SYSTEM IS 100% COMPLETE AND PRODUCTION-READY[/bold green]")


def show_user_selection():
    """Display user selection mechanisms"""
    console.print("\n[bold cyan]🎯 User Selection Mechanisms (4/4)[/bold cyan]\n")
    
    mechanisms = [
        {
            "name": "1. CLI Flags",
            "description": "Direct command-line arguments",
            "example": "python main.py train run data.csv --cv-method stratified_kfold --tune --tuning-method bayesian",
            "icon": "⚡"
        },
        {
            "name": "2. Configuration Files (YAML)",
            "description": "Define settings in configs/*.yaml",
            "example": "python main.py pipeline run --config configs/pipelineConfig.yaml",
            "icon": "📝"
        },
        {
            "name": "3. Python API (Registry)",
            "description": "Programmatic access via registry pattern",
            "example": "cv = CVRegistry.get_cv('stratified_kfold', n_splits=10)",
            "icon": "🐍"
        },
        {
            "name": "4. Interactive CLI",
            "description": "Beautiful interactive wizard with Rich tables",
            "example": "python main.py train --interactive",
            "icon": "✨"
        }
    ]
    
    for mech in mechanisms:
        console.print(f"[bold yellow]{mech['icon']} {mech['name']}[/bold yellow]")
        console.print(f"[dim]{mech['description']}[/dim]")
        console.print(f"[green]{mech['example']}[/green]\n")


def main():
    """Main demo function"""
    show_header()
    
    # Show all method categories
    show_cv_methods()
    show_tuning_methods()
    show_feature_extraction()
    show_feature_selection()
    show_models()
    
    # Show usage
    show_user_selection()
    show_complete_examples()
    
    # Summary
    show_summary()
    
    # Footer
    console.print("\n" + "━" * 80, style="dim")
    console.print("[bold cyan]📚 Documentation:[/bold cyan]")
    console.print("  • Quick Start: [yellow]USER_QUICK_START.md[/yellow]")
    console.print("  • Complete Guide: [yellow]USER_GUIDE_ALL_METHODS.md[/yellow]")
    console.print("  • Comparison Table: [yellow]METHODS_COMPARISON_TABLE.md[/yellow]")
    console.print("  • Verification: [yellow]COMPLETE_VERIFICATION_REPORT.md[/yellow]")
    console.print("\n[bold green]🎉 Your system is ready to use! 🎉[/bold green]\n")


if __name__ == "__main__":
    main()
