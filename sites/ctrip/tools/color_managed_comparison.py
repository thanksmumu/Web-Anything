import hashlib
import io
from pathlib import Path

from PIL import Image, ImageChops, ImageCms, ImageStat


def load_srgb(path):
    image = Image.open(path)
    embedded = image.info.get('icc_profile')
    if embedded:
        profile = ImageCms.ImageCmsProfile(io.BytesIO(embedded))
        profile_name = ImageCms.getProfileDescription(profile).strip()
        rendered = ImageCms.profileToProfile(image, profile, ImageCms.createProfile('sRGB'), outputMode='RGB')
    else:
        profile_name = 'untagged; browser PNG assumed sRGB'
        rendered = image.convert('RGB')
    return rendered, {'profile': profile_name, 'embedded_icc': bool(embedded), 'sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest(), 'dimensions': list(image.size)}


def compare_screenshots(source_path, candidate_path, output_path):
    source, source_metadata = load_srgb(source_path)
    candidate, candidate_metadata = load_srgb(candidate_path)
    if source.size != candidate.size:
        raise ValueError('Screenshot dimensions differ')
    pair = Image.new('RGB', (source.width * 2, source.height))
    pair.paste(source)
    pair.paste(candidate, (source.width, 0))
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    pair.save(output_path, icc_profile=profile)
    raw_source = Image.open(source_path).convert('RGB')
    raw_candidate = Image.open(candidate_path).convert('RGB')
    return {
        'source': source_metadata,
        'candidate': candidate_metadata,
        'comparison_space': 'sRGB via embedded ICC profiles; originals unchanged',
        'rendering_intent': 'Pillow/LittleCMS default perceptual',
        'mean_absolute_channel_difference': sum(ImageStat.Stat(ImageChops.difference(source, candidate)).mean) / 3,
        'raw_mean_absolute_channel_difference': sum(ImageStat.Stat(ImageChops.difference(raw_source, raw_candidate)).mean) / 3,
        'acceptance': 'Diagnostic only; no threshold or status is set by color conversion. Resource, geometry and visual checks remain required.'
    }
