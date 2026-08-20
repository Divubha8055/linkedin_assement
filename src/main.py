import argparse
from profile_extract import harvest_graduates
from logger import get_custom_logger

logger = get_custom_logger("MainApp")

def main():
    parser = argparse.ArgumentParser(description="LinkedIn Graduate Collection Pipeline")
    parser.add_argument(
        "--institution", 
        type=str, 
        required=True, 
        help="Name of the university/college (e.g., 'LD College of Engineering')"
    )
    parser.add_argument(
        "--pages", 
        type=int, 
        default=5, 
        help="Number of pagination search pages to harvest (default: 5)"
    )
    parser.add_argument(
        "--no-dispatch", 
        action="store_true", 
        help="Only harvest search results to CSV without submitting to Celery"
    )

    args = parser.parse_args()

    logger.info(f"Initializing collection pipeline for target: {args.institution}")
    harvest_graduates(
        institution=args.institution,
        max_pages=args.pages,
        dispatch_to_celery=not args.no_dispatch
    )
    logger.info("Pipeline execution completed.")

if __name__ == "__main__":
    main()