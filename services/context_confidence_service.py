def calculate_context_confidence(results):
    """
    Calculate weighted context confidence from retrieved results.
    
    Args:
        results (list): List of retrieved items from composite_retrieval()
    
    Returns:
        dict: Dictionary with context_confidence and results
    """
    if not results:
        return {
            "context_confidence": 0.0,
            "results": []
        }
    
    weighted_sum = 0.0
    weight_sum = 0.0
    
    for item in results:
        distance = item["distance"]
        source_confidence = item["metadata"]["source_confidence"]
        
        # Calculate weight: 1 / (1 + distance)
        weight = 1 / (1 + distance)
        
        # Accumulate weighted sum
        weighted_sum += source_confidence * weight
        weight_sum += weight
    
    # Calculate weighted context confidence
    context_confidence = weighted_sum / weight_sum
    
    # Round to two decimal places
    context_confidence = round(context_confidence, 2)
    
    return {
        "context_confidence": context_confidence,
        "results": results
    }
