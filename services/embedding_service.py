from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer

from services.media_storage_service import get_media_root

# Load the embedding model at module level (initialized once)
model = SentenceTransformer("BAAI/bge-small-en-v1.5")

OPENCLIP_MODEL_NAME = "ViT-B-32"
OPENCLIP_PRETRAINED = "openai"
OPENCLIP_EMBEDDING_DIMENSION = 512
OPENCLIP_IMAGE_SIZE = 224
OPENCLIP_MEAN = (0.48145466, 0.4578275, 0.40821073)
OPENCLIP_STD = (0.26862954, 0.26130258, 0.27577711)


def _ensure_torchvision_stub():
    """
    OpenCLIP imports torchvision at package load time. Some Python/torch builds
    (notably Python 3.14) ship a broken torchvision binary. Always install a
    minimal stub before importing OpenCLIP so ViT-B-32 encoding works without
    relying on torchvision transforms/ops. Image preprocessing is done in
    _preprocess_clip_image instead.
    """
    import sys
    import types
    from torch import nn

    class FrozenBatchNorm2d(nn.Module):
        def __init__(self, num_features, eps=1e-5):
            super().__init__()
            self.num_features = num_features
            self.eps = eps
            self.register_buffer("weight", torch.ones(num_features))
            self.register_buffer("bias", torch.zeros(num_features))
            self.register_buffer("running_mean", torch.zeros(num_features))
            self.register_buffer("running_var", torch.ones(num_features))

        def forward(self, x):
            return x

    class _UnusedTransform:
        def __init__(self, *args, **kwargs):
            pass

        def __call__(self, image):
            return image

    class InterpolationMode:
        NEAREST = "nearest"
        BILINEAR = "bilinear"
        BICUBIC = "bicubic"

    tv = types.ModuleType("torchvision")
    tv_ops = types.ModuleType("torchvision.ops")
    tv_ops_misc = types.ModuleType("torchvision.ops.misc")
    tv_transforms = types.ModuleType("torchvision.transforms")
    tv_ops_misc.FrozenBatchNorm2d = FrozenBatchNorm2d
    tv_transforms.Normalize = _UnusedTransform
    tv_transforms.Compose = _UnusedTransform
    tv_transforms.RandomResizedCrop = _UnusedTransform
    tv_transforms.InterpolationMode = InterpolationMode
    tv_transforms.ToTensor = _UnusedTransform
    tv_transforms.Resize = _UnusedTransform
    tv_transforms.CenterCrop = _UnusedTransform
    tv_transforms.ColorJitter = _UnusedTransform
    tv_transforms.Grayscale = _UnusedTransform
    tv_transforms.RandomHorizontalFlip = _UnusedTransform
    tv_transforms.GaussianBlur = _UnusedTransform
    tv_transforms.RandomRotation = _UnusedTransform
    tv_transforms.RandomAffine = _UnusedTransform
    tv.ops = tv_ops
    tv_ops.misc = tv_ops_misc
    tv.transforms = tv_transforms
    sys.modules["torchvision"] = tv
    sys.modules["torchvision.ops"] = tv_ops
    sys.modules["torchvision.ops.misc"] = tv_ops_misc
    sys.modules["torchvision.transforms"] = tv_transforms


def _preprocess_clip_image(image):
    """OpenAI CLIP / OpenCLIP ViT-B-32 image preprocessing without torchvision."""
    image = image.convert("RGB")
    width, height = image.size
    if width < height:
        new_width = OPENCLIP_IMAGE_SIZE
        new_height = int(round(height * OPENCLIP_IMAGE_SIZE / width))
    else:
        new_height = OPENCLIP_IMAGE_SIZE
        new_width = int(round(width * OPENCLIP_IMAGE_SIZE / height))

    image = image.resize((new_width, new_height), Image.BICUBIC)
    width, height = image.size
    left = max((width - OPENCLIP_IMAGE_SIZE) // 2, 0)
    top = max((height - OPENCLIP_IMAGE_SIZE) // 2, 0)
    image = image.crop(
        (left, top, left + OPENCLIP_IMAGE_SIZE, top + OPENCLIP_IMAGE_SIZE)
    )

    array = np.asarray(image).astype(np.float32) / 255.0
    tensor = torch.from_numpy(array).permute(2, 0, 1)
    mean = torch.tensor(OPENCLIP_MEAN).view(3, 1, 1)
    std = torch.tensor(OPENCLIP_STD).view(3, 1, 1)
    return (tensor - mean) / std


@lru_cache(maxsize=1)
def _get_openclip():
    """Load OpenCLIP image/text encoders once (lazy)."""
    _ensure_torchvision_stub()
    import open_clip

    clip_model = open_clip.create_model(
        OPENCLIP_MODEL_NAME,
        pretrained=OPENCLIP_PRETRAINED,
        force_quick_gelu=True,
    )
    clip_model.eval()
    tokenizer = open_clip.get_tokenizer(OPENCLIP_MODEL_NAME)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    clip_model = clip_model.to(device)
    return clip_model, tokenizer, device


def generate_embeddings(chunks):
    """
    Generate embeddings for a list of text chunks.
    
    Args:
        chunks (list): List of text chunks
    
    Returns:
        list: List of embeddings (one per chunk)
    """
    embeddings = model.encode(chunks, normalize_embeddings=True)
    return embeddings.tolist()


def generate_query_embedding(query):
    """
    Generate an embedding for a single query string.
    
    Args:
        query (str): The query string
    
    Returns:
        list: The query embedding as a Python list
    """
    embedding = model.encode([query], normalize_embeddings=True)
    return embedding.tolist()


def _resolve_media_path(media_path):
    path = Path(media_path)
    if path.is_file():
        return path
    return get_media_root() / media_path


def generate_image_embeddings(media_paths):
    """
    Generate OpenCLIP embeddings directly from extracted image files.

    Args:
        media_paths (list): Relative or absolute paths to image files

    Returns:
        list: List of image embeddings (one per path)
    """
    clip_model, _, device = _get_openclip()
    embeddings = []

    for media_path in media_paths:
        image_path = _resolve_media_path(media_path)
        image = Image.open(image_path)
        image_tensor = _preprocess_clip_image(image).unsqueeze(0).to(device)

        with torch.no_grad():
            features = clip_model.encode_image(image_tensor)
            features = features / features.norm(dim=-1, keepdim=True)

        embeddings.append(features[0].detach().cpu().tolist())

    return embeddings


def generate_image_query_embedding(query):
    """
    Generate an OpenCLIP text-encoder embedding for image retrieval.

    Args:
        query (str): The search query

    Returns:
        list: Nested list containing the query embedding (matches BGE query shape)
    """
    clip_model, tokenizer, device = _get_openclip()
    text_tokens = tokenizer([query]).to(device)

    with torch.no_grad():
        features = clip_model.encode_text(text_tokens)
        features = features / features.norm(dim=-1, keepdim=True)

    return [features[0].detach().cpu().tolist()]
