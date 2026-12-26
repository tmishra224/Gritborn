"""An artificial universe of mechanical evolution. The folder still has the project's first name."""
import os

NAME, TAGLINE = "Gritborn", "No blueprints. Only survivors."      # what people see, everywhere

# Before NumPy is loaded. Its maths library otherwise sets memory aside for every CPU thread in every worker, 0.8 GB
# each on 24 threads, and nothing here multiplies large matrices.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

__version__ = "0.1.0"
