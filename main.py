"""CLI 入口：python main.py [--cycles N]  （N 为进化轮数，默认 2）"""
import argparse

from pipeline import run_pipeline


def main() -> None:
    ap = argparse.ArgumentParser(description="自改进 Agent RAG：临床试验方案生成")
    ap.add_argument("--cycles", type=int, default=2, help="进化轮数")
    args = ap.parse_args()
    run_pipeline(cycles=args.cycles)


if __name__ == "__main__":
    main()
