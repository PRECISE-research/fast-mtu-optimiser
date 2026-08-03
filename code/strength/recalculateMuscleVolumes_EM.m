function [mInfo] = recalculateMuscleVolumes_EM(mInfo, tV)

mnames = {mInfo.muscleNames}; 
imultiseg = ~cellfun(@isempty,regexp(mnames, '\d')) ... % find muscles containing a number (mulitple segments)
    | contains(mnames, {'addmag','edl','ehl','per', 'gemelli'}) ; %in raja addmag is not divided by numbers, handsfield combines (i) edl, ehl and (ii) per brev+long

% Recalculate volume for specific muscles
for ii = 1:length(mnames)
    if mInfo(ii).b1 ~= 0 && mInfo(ii).b2 ~=0 % no coefficients for these muscles
        mInfo(ii).updatedVolume = ((mInfo(ii).b1) * tV) + mInfo(ii).b2;        
        if imultiseg(ii) == 1
            mcheck = regexprep(mnames{ii}, '\d+', ''); % remove digit
            iseg = find(contains(mnames, mcheck(1:end-2)) & contains(cellfun(@(v)v(end),mnames,'UniformOutput', false), mcheck(end)));
            if length(iseg) == 1 
                if contains(mcheck, 'addmag') 
                    iseg = find(contains(mnames, 'addmag') & contains(cellfun(@(v)v(end),mnames,'UniformOutput', false), mcheck(end)));
                elseif contains(mcheck, {'edl','ehl'})
                    iseg = find(contains(mnames, {'edl','ehl'}) & contains(cellfun(@(v)v(end),mnames,'UniformOutput', false), mcheck(end)));
                elseif contains(mcheck, {'per'})
                    iseg = find(contains(mnames, {'per'}) & contains(cellfun(@(v)v(end),mnames,'UniformOutput', false), mcheck(end)));
                elseif contains(mcheck, {'gemelli'})
                    iseg = find(contains(mnames, {'gemelli'}) & contains(cellfun(@(v)v(end),mnames,'UniformOutput', false), mcheck(end)));
                end                
            end 
                
            % redistributing volume over segments segment as original model
            totPresentVol = 0;
            for k = 1:length(iseg)
                totPresentVol = totPresentVol + mInfo(iseg(k)).presentVolume;
            end
            
            if contains(mcheck, {'gemelli'})
                mInfo(ii).updatedVolume =  mInfo(ii).updatedVolume *1/3; %gemelli + obt internus post= small external rotators 
            elseif contains(mcheck, {'obt_internus'})
                iseg = find(contains(mnames, {'gemelli'}) & contains(cellfun(@(v)v(end),mnames,'UniformOutput', false), mcheck(end)));
                volume_gemelli = ((mInfo(iseg(1)).b1) * tV) + mInfo(iseg(1)).b2;
                mInfo(ii).updatedVolume = (mInfo(ii).updatedVolume + volume_gemelli/3) * 1/3;
            else                
                mInfo(ii).updatedVolume = mInfo(ii).updatedVolume * mInfo(ii).presentVolume/ totPresentVol;
            end
        end
    else
        mInfo(ii).updatedVolume = mInfo(ii).presentVolume;
    end
end
end